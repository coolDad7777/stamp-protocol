// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title StampBillingAnchor
 * @notice Immutable on-chain registry of Merkle roots for STAMP Protocol billing batches.
 *
 * Design
 * ------
 * Each treatment center periodically submits a Merkle root that commits to a
 * batch of billing records stored off-chain.  The root is permanently recorded
 * here — insurers, auditors, and regulators can verify any individual record's
 * authenticity without accessing the full batch:
 *
 *   1. Treatment center provides: record_hash, proof_steps[], anchor_id
 *   2. Auditor fetches merkle_root for anchor_id via getAnchor()
 *   3. Auditor recomputes the Merkle path from record_hash using proof_steps
 *   4. If the computed root == stored root → record is genuine and unaltered
 *
 * Privacy: only Merkle roots live on-chain — no PII, no PHI.
 *
 * Gas: ~50–80k gas per submitAnchor call on Polygon PoS (~$0.001–0.002).
 */
contract StampBillingAnchor {

    // -----------------------------------------------------------------------
    // Events
    // -----------------------------------------------------------------------

    event AnchorSubmitted(
        uint256 indexed anchorId,
        bytes32 indexed merkleRoot,
        address indexed submitter,
        string treatmentCenterId,
        uint256 recordCount,
        uint256 timestamp
    );

    // -----------------------------------------------------------------------
    // Storage
    // -----------------------------------------------------------------------

    struct Anchor {
        bytes32 merkleRoot;
        uint256 timestamp;
        uint256 recordCount;
        address submitter;
        string treatmentCenterId;
    }

    /// @dev anchorId => Anchor (anchorId starts at 1)
    mapping(uint256 => Anchor) private _anchors;

    /// @dev Total number of anchors ever submitted
    uint256 public anchorCount;

    /// @dev treatment center ID string => list of anchor IDs they submitted
    mapping(string => uint256[]) private _centerAnchors;

    // -----------------------------------------------------------------------
    // Write
    // -----------------------------------------------------------------------

    /**
     * @notice Submit a Merkle root for a batch of billing records.
     * @param merkleRoot    The Merkle root of the billing record hash batch.
     * @param recordCount   Number of records in this batch (informational).
     * @param treatmentCenterId  Opaque string identifier for the treatment center.
     * @return anchorId     The ID assigned to this anchor (use to retrieve it later).
     */
    function submitAnchor(
        bytes32 merkleRoot,
        uint256 recordCount,
        string calldata treatmentCenterId
    ) external returns (uint256 anchorId) {
        require(merkleRoot != bytes32(0), "Merkle root cannot be zero");
        require(recordCount > 0, "Record count must be positive");
        require(bytes(treatmentCenterId).length > 0, "Treatment center ID required");

        anchorCount++;
        anchorId = anchorCount;

        _anchors[anchorId] = Anchor({
            merkleRoot: merkleRoot,
            timestamp: block.timestamp,
            recordCount: recordCount,
            submitter: msg.sender,
            treatmentCenterId: treatmentCenterId
        });

        _centerAnchors[treatmentCenterId].push(anchorId);

        emit AnchorSubmitted(
            anchorId,
            merkleRoot,
            msg.sender,
            treatmentCenterId,
            recordCount,
            block.timestamp
        );
    }

    // -----------------------------------------------------------------------
    // Read
    // -----------------------------------------------------------------------

    /**
     * @notice Retrieve an anchor by ID.
     */
    function getAnchor(uint256 anchorId)
        external
        view
        returns (
            bytes32 merkleRoot,
            uint256 timestamp,
            uint256 recordCount,
            address submitter,
            string memory treatmentCenterId
        )
    {
        require(anchorId > 0 && anchorId <= anchorCount, "Anchor does not exist");
        Anchor storage a = _anchors[anchorId];
        return (a.merkleRoot, a.timestamp, a.recordCount, a.submitter, a.treatmentCenterId);
    }

    /**
     * @notice Return all anchor IDs ever submitted by a treatment center.
     */
    function getAnchorsByCenter(string calldata treatmentCenterId)
        external
        view
        returns (uint256[] memory)
    {
        return _centerAnchors[treatmentCenterId];
    }

    /**
     * @notice Verify a Merkle proof on-chain (optional — clients can also do this off-chain).
     *
     * @param anchorId      The anchor whose root to verify against.
     * @param leafHash      SHA-256 hash of the billing record (as bytes32).
     * @param proof         Merkle proof: alternating (sibling_hash, isRight) pairs.
     *                      isRight == true means the sibling is to the right of the current node.
     */
    function verifyProof(
        uint256 anchorId,
        bytes32 leafHash,
        bytes32[] calldata proof,
        bool[] calldata proofFlags
    ) external view returns (bool) {
        require(anchorId > 0 && anchorId <= anchorCount, "Anchor does not exist");
        require(proof.length == proofFlags.length, "Proof and flags length mismatch");

        bytes32 root = _anchors[anchorId].merkleRoot;
        bytes32 current = _leafHash(leafHash);

        for (uint256 i = 0; i < proof.length; i++) {
            if (proofFlags[i]) {
                // sibling is to the right
                current = _nodeHash(current, proof[i]);
            } else {
                // sibling is to the left
                current = _nodeHash(proof[i], current);
            }
        }

        return current == root;
    }

    // -----------------------------------------------------------------------
    // Internal hash helpers — must match Python MerkleTree implementation
    // -----------------------------------------------------------------------

    /// @dev Domain-separated leaf hash: SHA-256(0x00 || value)
    function _leafHash(bytes32 value) internal pure returns (bytes32) {
        return sha256(abi.encodePacked(bytes1(0x00), value));
    }

    /// @dev Domain-separated node hash: SHA-256(0x01 || left || right)
    function _nodeHash(bytes32 left, bytes32 right) internal pure returns (bytes32) {
        return sha256(abi.encodePacked(bytes1(0x01), left, right));
    }
}
