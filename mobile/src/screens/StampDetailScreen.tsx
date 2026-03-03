import React, { useState } from 'react';
import {
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  ScrollView,
  Share,
  Alert,
} from 'react-native';
import { RouteProp } from '@react-navigation/native';
import { StackNavigationProp } from '@react-navigation/stack';
import QRCode from 'react-native-qrcode-svg';
import { StampsStackParamList, LocalStamp } from '../types';

type StampDetailNavigationProp = StackNavigationProp<StampsStackParamList, 'StampDetail'>;
type StampDetailRouteProp = RouteProp<StampsStackParamList, 'StampDetail'>;

interface Props {
  navigation: StampDetailNavigationProp;
  route: StampDetailRouteProp;
}

function isStampValid(stamp: LocalStamp): boolean {
  try {
    return new Date(stamp.expires_at) > new Date();
  } catch {
    return false;
  }
}

function formatDateTime(dateString: string): string {
  try {
    const date = new Date(dateString);
    return date.toLocaleString([], {
      weekday: 'long',
      year: 'numeric',
      month: 'long',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return dateString;
  }
}

function formatRelativeTime(dateString: string): string {
  try {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = date.getTime() - now.getTime();
    const absDiff = Math.abs(diffMs);
    const hours = Math.floor(absDiff / 3600000);
    const minutes = Math.floor((absDiff % 3600000) / 60000);

    if (diffMs < 0) {
      if (hours < 1) return `Expired ${minutes}m ago`;
      if (hours < 24) return `Expired ${hours}h ago`;
      return `Expired ${Math.floor(hours / 24)}d ago`;
    }
    if (hours < 1) return `Expires in ${minutes}m`;
    if (hours < 24) return `Expires in ${hours}h ${minutes}m`;
    return `Expires in ${Math.floor(hours / 24)}d`;
  } catch {
    return '';
  }
}

export default function StampDetailScreen({ navigation, route }: Props) {
  const { stamp } = route.params;
  const valid = isStampValid(stamp);
  const [qrSize] = useState(220);

  const handleShare = async () => {
    try {
      await Share.share({
        message: `STAMP Protocol Attendance Token\n\nMeeting: ${stamp.meeting_name}\nGenerated: ${formatDateTime(stamp.generated_at)}\nExpires: ${formatDateTime(stamp.expires_at)}\n\nToken: ${stamp.stamp_token}`,
        title: 'STAMP Attendance Verification',
      });
    } catch (error) {
      Alert.alert('Share Failed', 'Unable to share the stamp token.');
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        {/* Meeting name and status */}
        <View style={styles.headerSection}>
          <Text style={styles.meetingName}>{stamp.meeting_name}</Text>
          <View style={[styles.statusBadge, valid ? styles.validBadge : styles.expiredBadge]}>
            <View style={[styles.statusDot, { backgroundColor: valid ? '#4caf50' : '#9da3b4' }]} />
            <Text style={[styles.statusText, valid ? styles.validText : styles.expiredText]}>
              {valid ? 'Valid — Show to your sponsor' : 'Expired'}
            </Text>
          </View>
        </View>

        {/* QR Code */}
        <View style={styles.qrSection}>
          <View style={[styles.qrContainer, !valid && styles.qrContainerExpired]}>
            {valid ? (
              <QRCode
                value={stamp.stamp_token}
                size={qrSize}
                backgroundColor="#ffffff"
                color="#1a1a2e"
              />
            ) : (
              <View style={[styles.expiredQrPlaceholder, { width: qrSize, height: qrSize }]}>
                <Text style={styles.expiredQrText}>EXPIRED</Text>
                <Text style={styles.expiredQrSubtext}>This stamp is no longer valid</Text>
              </View>
            )}
          </View>
          {valid && (
            <Text style={styles.qrInstruction}>
              Ask your sponsor to scan this QR code to verify your attendance
            </Text>
          )}
        </View>

        {/* Stamp details */}
        <View style={styles.detailsSection}>
          <Text style={styles.sectionTitle}>Stamp Details</Text>

          <View style={styles.detailRow}>
            <Text style={styles.detailLabel}>Meeting</Text>
            <Text style={styles.detailValue}>{stamp.meeting_name}</Text>
          </View>

          <View style={styles.detailRow}>
            <Text style={styles.detailLabel}>Generated</Text>
            <Text style={styles.detailValue}>{formatDateTime(stamp.generated_at)}</Text>
          </View>

          <View style={styles.detailRow}>
            <Text style={styles.detailLabel}>Expires</Text>
            <Text style={[styles.detailValue, !valid && styles.expiredDetailValue]}>
              {formatDateTime(stamp.expires_at)}
            </Text>
          </View>

          <View style={styles.detailRow}>
            <Text style={styles.detailLabel}>Status</Text>
            <Text style={[styles.detailValue, valid ? styles.validDetailValue : styles.expiredDetailValue]}>
              {formatRelativeTime(stamp.expires_at)}
            </Text>
          </View>

          <View style={styles.detailRow}>
            <Text style={styles.detailLabel}>Geohash</Text>
            <Text style={[styles.detailValue, styles.monoValue]}>{stamp.geohash}</Text>
          </View>

          <View style={styles.detailRow}>
            <Text style={styles.detailLabel}>Session ID</Text>
            <Text style={[styles.detailValue, styles.monoValue]} numberOfLines={1}>
              {stamp.meeting_instance_id.slice(0, 20)}...
            </Text>
          </View>
        </View>

        {/* Token (full, for manual verification) */}
        <View style={styles.tokenSection}>
          <Text style={styles.sectionTitle}>Token</Text>
          <Text style={styles.tokenText} selectable>
            {stamp.stamp_token}
          </Text>
          <Text style={styles.tokenNote}>
            This token can be manually verified by a sponsor or administrator.
          </Text>
        </View>

        {/* Privacy note */}
        <View style={styles.privacyNote}>
          <Text style={styles.privacyNoteText}>
            This stamp proves you attended a meeting without revealing your identity or location
            beyond what is mathematically encoded in the geohash.
          </Text>
        </View>
      </ScrollView>

      {/* Bottom actions */}
      {valid && (
        <View style={styles.bottomBar}>
          <TouchableOpacity style={styles.shareButton} onPress={handleShare} activeOpacity={0.85}>
            <Text style={styles.shareButtonText}>Share Token</Text>
          </TouchableOpacity>
        </View>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#1a1a2e',
  },
  scrollContent: {
    padding: 20,
    paddingBottom: 100,
  },
  headerSection: {
    marginBottom: 24,
  },
  meetingName: {
    fontSize: 24,
    fontWeight: '800',
    color: '#ffffff',
    marginBottom: 12,
    lineHeight: 30,
  },
  statusBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    borderRadius: 20,
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderWidth: 1,
  },
  validBadge: {
    backgroundColor: 'rgba(76, 175, 80, 0.12)',
    borderColor: 'rgba(76, 175, 80, 0.4)',
  },
  expiredBadge: {
    backgroundColor: 'rgba(157, 163, 180, 0.1)',
    borderColor: 'rgba(157, 163, 180, 0.3)',
  },
  statusDot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
    marginRight: 8,
  },
  statusText: {
    fontSize: 13,
    fontWeight: '600',
  },
  validText: {
    color: '#4caf50',
  },
  expiredText: {
    color: '#9da3b4',
  },
  qrSection: {
    alignItems: 'center',
    marginBottom: 28,
  },
  qrContainer: {
    backgroundColor: '#ffffff',
    borderRadius: 16,
    padding: 20,
    marginBottom: 14,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.25,
    shadowRadius: 12,
    elevation: 8,
  },
  qrContainerExpired: {
    opacity: 0.4,
  },
  expiredQrPlaceholder: {
    backgroundColor: '#f0f0f0',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 8,
  },
  expiredQrText: {
    fontSize: 24,
    fontWeight: '800',
    color: '#9da3b4',
    letterSpacing: 3,
  },
  expiredQrSubtext: {
    fontSize: 12,
    color: '#c4cad8',
    marginTop: 6,
    textAlign: 'center',
  },
  qrInstruction: {
    color: '#9da3b4',
    fontSize: 13,
    textAlign: 'center',
    lineHeight: 19,
    paddingHorizontal: 16,
  },
  detailsSection: {
    backgroundColor: '#252540',
    borderRadius: 14,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#35354a',
  },
  sectionTitle: {
    fontSize: 12,
    fontWeight: '700',
    color: '#5c6275',
    letterSpacing: 1,
    textTransform: 'uppercase',
    marginBottom: 14,
  },
  detailRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#35354a',
  },
  detailLabel: {
    color: '#9da3b4',
    fontSize: 13,
    flex: 0.4,
  },
  detailValue: {
    color: '#ffffff',
    fontSize: 13,
    fontWeight: '500',
    flex: 0.6,
    textAlign: 'right',
  },
  validDetailValue: {
    color: '#4caf50',
  },
  expiredDetailValue: {
    color: '#9da3b4',
  },
  monoValue: {
    fontFamily: 'monospace',
    fontSize: 12,
  },
  tokenSection: {
    backgroundColor: '#252540',
    borderRadius: 14,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#35354a',
  },
  tokenText: {
    color: '#8ab4f8',
    fontSize: 11,
    fontFamily: 'monospace',
    lineHeight: 18,
    marginBottom: 10,
  },
  tokenNote: {
    color: '#5c6275',
    fontSize: 12,
    lineHeight: 18,
  },
  privacyNote: {
    backgroundColor: '#1e2030',
    borderRadius: 10,
    padding: 14,
    borderWidth: 1,
    borderColor: '#35354a',
  },
  privacyNoteText: {
    color: '#5c6275',
    fontSize: 12,
    lineHeight: 19,
    textAlign: 'center',
  },
  bottomBar: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    backgroundColor: '#1a1a2e',
    borderTopWidth: 1,
    borderTopColor: '#252540',
    padding: 16,
    paddingBottom: 28,
  },
  shareButton: {
    backgroundColor: '#35354a',
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#4f8ef7',
  },
  shareButtonText: {
    color: '#4f8ef7',
    fontSize: 15,
    fontWeight: '700',
  },
});
