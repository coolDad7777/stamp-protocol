"""
Blockchain anchoring service.

Strategy
--------
1. Collect all unanchored BillingRecords for a treatment center.
2. Build a Merkle tree from their record_hashes.
3. Submit the Merkle root to the StampBillingAnchor smart contract on the
   configured EVM network (Polygon PoS by default — cheap gas, fast finality).
4. If no RPC URL is configured, store the anchor locally ("local" mode) so
   the system still works out of the box and operators can backfill later.

On-chain verification workflow (for insurers / auditors)
---------------------------------------------------------
  a. Treatment center gives auditor: record_hash, proof_steps, anchor_id.
  b. Auditor fetches merkle_root for that anchor_id from the smart contract
     (public, immutable) or from the local DB.
  c. Auditor runs MerkleTree.verify(root, record_hash, proof_steps).
  d. If True → the record existed in the anchored batch and has never been altered.

Web3 is an optional dependency.  If not installed, only "local" mode is available.
"""

import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.billing import BillingRecord, BlockchainAnchor
from app.services.merkle import MerkleTree

logger = logging.getLogger(__name__)

try:
    from web3 import Web3
    from web3.exceptions import ContractLogicError
    WEB3_AVAILABLE = True
except ImportError:
    WEB3_AVAILABLE = False
    logger.info("web3 not installed — blockchain anchoring will use 'local' mode only")


# Minimal ABI for StampBillingAnchor.sol
_CONTRACT_ABI = [
    {
        "inputs": [
            {"internalType": "bytes32", "name": "merkleRoot", "type": "bytes32"},
            {"internalType": "uint256", "name": "recordCount", "type": "uint256"},
            {"internalType": "string", "name": "treatmentCenterId", "type": "string"},
        ],
        "name": "submitAnchor",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [{"internalType": "uint256", "name": "anchorId", "type": "uint256"}],
        "name": "getAnchor",
        "outputs": [
            {"internalType": "bytes32", "name": "merkleRoot", "type": "bytes32"},
            {"internalType": "uint256", "name": "timestamp", "type": "uint256"},
            {"internalType": "uint256", "name": "recordCount", "type": "uint256"},
            {"internalType": "string", "name": "treatmentCenterId", "type": "string"},
        ],
        "stateMutability": "view",
        "type": "function",
    },
]


def get_unanchored_records(db: Session, treatment_center_id: UUID) -> list[BillingRecord]:
    """Return all BillingRecords for this center that have not yet been anchored."""
    return (
        db.query(BillingRecord)
        .filter(
            BillingRecord.treatment_center_id == treatment_center_id,
            BillingRecord.anchor_id == None,  # noqa: E711
        )
        .order_by(BillingRecord.chain_sequence.asc())
        .all()
    )


def anchor_records(
    db: Session,
    treatment_center_id: UUID,
    *,
    rpc_url: Optional[str] = None,
    contract_address: Optional[str] = None,
    private_key: Optional[str] = None,
    network: str = "local",
) -> BlockchainAnchor:
    """
    Build a Merkle tree from all unanchored records, optionally submit it
    on-chain, and persist a BlockchainAnchor record.

    Parameters
    ----------
    rpc_url          : HTTP(S) URL of EVM JSON-RPC endpoint (e.g. Infura, Alchemy)
    contract_address : Deployed StampBillingAnchor contract address
    private_key      : Funded EOA private key for signing the tx (hex, with 0x)
    network          : Human label stored in the anchor row ("local", "polygon", …)

    Returns the persisted BlockchainAnchor.
    """
    records = get_unanchored_records(db, treatment_center_id)
    if not records:
        raise ValueError("No unanchored billing records found for this treatment center")

    tree = MerkleTree([r.record_hash for r in records])
    merkle_root = tree.root  # "0x..." hex

    tx_hash: Optional[str] = None
    block_number: Optional[int] = None
    gas_used: Optional[int] = None
    actual_network = network

    if rpc_url and contract_address and private_key:
        if not WEB3_AVAILABLE:
            logger.warning("web3 not installed; skipping on-chain submission (local mode)")
            actual_network = "local"
        else:
            tx_hash, block_number, gas_used = _submit_to_chain(
                rpc_url=rpc_url,
                contract_address=contract_address,
                private_key=private_key,
                merkle_root_hex=merkle_root,
                record_count=len(records),
                treatment_center_id=str(treatment_center_id),
            )
    else:
        actual_network = "local"
        logger.info(
            "No RPC/contract config — storing Merkle root locally for treatment center %s",
            treatment_center_id,
        )

    anchor = BlockchainAnchor(
        treatment_center_id=treatment_center_id,
        merkle_root=merkle_root,
        records_count=len(records),
        leaf_hashes=[r.record_hash for r in records],
        network=actual_network,
        contract_address=contract_address,
        transaction_hash=tx_hash,
        block_number=block_number,
        gas_used=gas_used,
        anchored_at=datetime.now(timezone.utc),
        confirmed_at=datetime.now(timezone.utc) if actual_network == "local" else None,
    )
    db.add(anchor)
    db.flush()

    # Link all records to this anchor
    for record in records:
        record.anchor_id = anchor.id
    db.flush()

    return anchor


def _submit_to_chain(
    *,
    rpc_url: str,
    contract_address: str,
    private_key: str,
    merkle_root_hex: str,
    record_count: int,
    treatment_center_id: str,
) -> tuple[str, int, int]:
    """Submit Merkle root to the StampBillingAnchor contract. Returns (tx_hash, block_number, gas_used)."""
    w3 = Web3(Web3.HTTPProvider(rpc_url))
    if not w3.is_connected():
        raise ConnectionError(f"Cannot connect to EVM node at {rpc_url}")

    contract = w3.eth.contract(
        address=Web3.to_checksum_address(contract_address),
        abi=_CONTRACT_ABI,
    )
    account = w3.eth.account.from_key(private_key)
    nonce = w3.eth.get_transaction_count(account.address)

    # Convert "0x..." hex root to bytes32
    root_bytes = bytes.fromhex(merkle_root_hex[2:])

    tx = contract.functions.submitAnchor(
        root_bytes,
        record_count,
        treatment_center_id,
    ).build_transaction(
        {
            "from": account.address,
            "nonce": nonce,
            "gas": 200_000,
            "gasPrice": w3.eth.gas_price,
        }
    )
    signed = w3.eth.account.sign_transaction(tx, private_key)
    tx_hash_bytes = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash_bytes, timeout=120)

    return (
        receipt.transactionHash.hex(),
        receipt.blockNumber,
        receipt.gasUsed,
    )


def get_merkle_proof(
    db: Session,
    billing_record_id: UUID,
) -> Optional[dict]:
    """
    Return the Merkle proof for a single BillingRecord so an auditor can
    verify inclusion without seeing other records in the batch.

    Returns None if the record has not been anchored yet.
    """
    record: Optional[BillingRecord] = db.query(BillingRecord).filter(
        BillingRecord.id == billing_record_id
    ).first()
    if record is None or record.anchor_id is None:
        return None

    anchor: BlockchainAnchor = db.query(BlockchainAnchor).filter(
        BlockchainAnchor.id == record.anchor_id
    ).first()
    if anchor is None:
        return None

    leaf_hashes: list[str] = anchor.leaf_hashes
    try:
        leaf_index = leaf_hashes.index(record.record_hash)
    except ValueError:
        logger.error("record_hash %s not found in anchor %s leaf_hashes", record.record_hash, anchor.id)
        return None

    tree = MerkleTree(leaf_hashes)
    proof_steps = tree.proof(leaf_index)

    return {
        "billing_record_id": str(billing_record_id),
        "record_hash": record.record_hash,
        "anchor_id": str(anchor.id),
        "merkle_root": anchor.merkle_root,
        "network": anchor.network,
        "transaction_hash": anchor.transaction_hash,
        "block_number": anchor.block_number,
        "anchored_at": anchor.anchored_at.isoformat() if anchor.anchored_at else None,
        "proof_steps": proof_steps,
        "leaf_index": leaf_index,
        "batch_size": len(leaf_hashes),
    }


def verify_proof_locally(
    merkle_root: str,
    record_hash: str,
    proof_steps: list[dict],
) -> bool:
    """Convenience wrapper — verify a proof without DB access."""
    return MerkleTree.verify(merkle_root, record_hash, proof_steps)
