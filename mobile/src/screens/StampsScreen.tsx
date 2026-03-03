import React, { useState, useCallback } from 'react';
import {
  View,
  Text,
  FlatList,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  Alert,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { StackNavigationProp } from '@react-navigation/stack';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { LocalStamp, StampsStackParamList } from '../types';
import { STORAGE_KEYS } from '../api/client';

type StampsScreenNavigationProp = StackNavigationProp<StampsStackParamList, 'StampList'>;

interface Props {
  navigation: StampsScreenNavigationProp;
}

function isStampValid(stamp: LocalStamp): boolean {
  try {
    const expiresAt = new Date(stamp.expires_at);
    return expiresAt > new Date();
  } catch {
    return false;
  }
}

function formatDate(dateString: string): string {
  try {
    const date = new Date(dateString);
    return date.toLocaleDateString([], {
      weekday: 'short',
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  } catch {
    return dateString;
  }
}

function formatExpiry(dateString: string): string {
  try {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = date.getTime() - now.getTime();
    if (diffMs < 0) {
      const pastMs = Math.abs(diffMs);
      const pastHours = Math.floor(pastMs / 3600000);
      if (pastHours < 24) return `Expired ${pastHours}h ago`;
      const pastDays = Math.floor(pastHours / 24);
      return `Expired ${pastDays}d ago`;
    }
    const hours = Math.floor(diffMs / 3600000);
    if (hours < 24) return `Expires in ${hours}h`;
    const days = Math.floor(hours / 24);
    return `Expires in ${days}d`;
  } catch {
    return '';
  }
}

function StampCard({
  stamp,
  onPress,
  onDelete,
}: {
  stamp: LocalStamp;
  onPress: () => void;
  onDelete: () => void;
}) {
  const valid = isStampValid(stamp);

  return (
    <TouchableOpacity style={styles.card} onPress={onPress} activeOpacity={0.8}>
      <View style={styles.cardLeft}>
        <View style={[styles.validityDot, { backgroundColor: valid ? '#4caf50' : '#9da3b4' }]} />
      </View>

      <View style={styles.cardContent}>
        <View style={styles.cardHeader}>
          <Text style={styles.meetingName} numberOfLines={1}>
            {stamp.meeting_name}
          </Text>
          <View style={[styles.statusBadge, valid ? styles.validBadge : styles.expiredBadge]}>
            <Text style={[styles.statusText, valid ? styles.validText : styles.expiredText]}>
              {valid ? 'Valid' : 'Expired'}
            </Text>
          </View>
        </View>

        <Text style={styles.dateText}>{formatDate(stamp.generated_at)}</Text>

        <View style={styles.cardMeta}>
          <Text style={styles.expiryText}>{formatExpiry(stamp.expires_at)}</Text>
          <Text style={styles.tokenPreview}>
            {stamp.stamp_token.slice(0, 12)}...
          </Text>
        </View>
      </View>

      <TouchableOpacity
        style={styles.deleteButton}
        onPress={onDelete}
        hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
      >
        <Text style={styles.deleteButtonText}>X</Text>
      </TouchableOpacity>
    </TouchableOpacity>
  );
}

export default function StampsScreen({ navigation }: Props) {
  const [stamps, setStamps] = useState<LocalStamp[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  // Reload stamps every time this screen is focused
  useFocusEffect(
    useCallback(() => {
      loadStamps();
    }, [])
  );

  const loadStamps = async () => {
    try {
      const stored = await AsyncStorage.getItem(STORAGE_KEYS.STAMPS);
      const parsed: LocalStamp[] = stored ? JSON.parse(stored) : [];
      // Sort by generated_at descending
      parsed.sort(
        (a, b) => new Date(b.generated_at).getTime() - new Date(a.generated_at).getTime()
      );
      setStamps(parsed);
    } catch (error) {
      console.error('Failed to load stamps:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const deleteStamp = (stampId: string) => {
    Alert.alert('Delete Stamp', 'Remove this stamp from your device? This cannot be undone.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: async () => {
          try {
            const updated = stamps.filter((s) => s.id !== stampId);
            await AsyncStorage.setItem(STORAGE_KEYS.STAMPS, JSON.stringify(updated));
            setStamps(updated);
          } catch (error) {
            Alert.alert('Error', 'Failed to delete stamp.');
          }
        },
      },
    ]);
  };

  const validCount = stamps.filter(isStampValid).length;
  const totalCount = stamps.length;

  const renderStamp = ({ item }: { item: LocalStamp }) => (
    <StampCard
      stamp={item}
      onPress={() => navigation.navigate('StampDetail', { stamp: item })}
      onDelete={() => deleteStamp(item.id)}
    />
  );

  const renderEmpty = () => (
    <View style={styles.emptyContainer}>
      <Text style={styles.emptyIcon}>S</Text>
      <Text style={styles.emptyTitle}>No stamps yet</Text>
      <Text style={styles.emptySubtitle}>
        Check in to a meeting and generate a stamp to see it here. Stamps are saved on your
        device.
      </Text>
    </View>
  );

  if (isLoading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.headerBar}>
          <Text style={styles.headerTitle}>My Stamps</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.headerBar}>
        <Text style={styles.headerTitle}>My Stamps</Text>
        {totalCount > 0 && (
          <Text style={styles.headerMeta}>
            {validCount} valid of {totalCount}
          </Text>
        )}
      </View>

      {totalCount > 0 && (
        <View style={styles.summaryBar}>
          <View style={styles.summaryItem}>
            <Text style={styles.summaryNumber}>{validCount}</Text>
            <Text style={styles.summaryLabel}>Valid</Text>
          </View>
          <View style={styles.summaryDivider} />
          <View style={styles.summaryItem}>
            <Text style={styles.summaryNumber}>{totalCount - validCount}</Text>
            <Text style={styles.summaryLabel}>Expired</Text>
          </View>
          <View style={styles.summaryDivider} />
          <View style={styles.summaryItem}>
            <Text style={styles.summaryNumber}>{totalCount}</Text>
            <Text style={styles.summaryLabel}>Total</Text>
          </View>
        </View>
      )}

      <FlatList
        data={stamps}
        renderItem={renderStamp}
        keyExtractor={(item) => item.id}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
        ListEmptyComponent={renderEmpty}
      />

      {stamps.length > 0 && (
        <View style={styles.bottomNote}>
          <Text style={styles.bottomNoteText}>
            Tap a stamp to show the QR code to your sponsor
          </Text>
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
  headerBar: {
    paddingHorizontal: 20,
    paddingVertical: 16,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderBottomWidth: 1,
    borderBottomColor: '#252540',
  },
  headerTitle: {
    fontSize: 22,
    fontWeight: '800',
    color: '#ffffff',
  },
  headerMeta: {
    color: '#9da3b4',
    fontSize: 14,
  },
  summaryBar: {
    flexDirection: 'row',
    backgroundColor: '#252540',
    borderBottomWidth: 1,
    borderBottomColor: '#35354a',
    paddingVertical: 14,
  },
  summaryItem: {
    flex: 1,
    alignItems: 'center',
  },
  summaryNumber: {
    color: '#ffffff',
    fontSize: 20,
    fontWeight: '800',
    marginBottom: 2,
  },
  summaryLabel: {
    color: '#9da3b4',
    fontSize: 12,
    letterSpacing: 0.5,
  },
  summaryDivider: {
    width: 1,
    backgroundColor: '#35354a',
    marginVertical: 4,
  },
  listContent: {
    padding: 16,
    paddingBottom: 80,
    flexGrow: 1,
  },
  card: {
    backgroundColor: '#252540',
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    flexDirection: 'row',
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#35354a',
  },
  cardLeft: {
    marginRight: 14,
  },
  validityDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
  },
  cardContent: {
    flex: 1,
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 4,
  },
  meetingName: {
    color: '#ffffff',
    fontSize: 15,
    fontWeight: '700',
    flex: 1,
    marginRight: 8,
  },
  statusBadge: {
    borderRadius: 5,
    paddingHorizontal: 7,
    paddingVertical: 3,
  },
  validBadge: {
    backgroundColor: 'rgba(76, 175, 80, 0.15)',
  },
  expiredBadge: {
    backgroundColor: 'rgba(157, 163, 180, 0.15)',
  },
  statusText: {
    fontSize: 11,
    fontWeight: '700',
  },
  validText: {
    color: '#4caf50',
  },
  expiredText: {
    color: '#9da3b4',
  },
  dateText: {
    color: '#9da3b4',
    fontSize: 13,
    marginBottom: 6,
  },
  cardMeta: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  expiryText: {
    color: '#5c6275',
    fontSize: 12,
  },
  tokenPreview: {
    color: '#35354a',
    fontSize: 11,
    fontFamily: 'monospace',
  },
  deleteButton: {
    marginLeft: 12,
    padding: 6,
  },
  deleteButtonText: {
    color: '#5c6275',
    fontSize: 14,
    fontWeight: '700',
  },
  emptyContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingTop: 80,
    paddingHorizontal: 32,
  },
  emptyIcon: {
    fontSize: 48,
    color: '#35354a',
    fontWeight: '800',
    marginBottom: 16,
  },
  emptyTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: '#ffffff',
    marginBottom: 8,
  },
  emptySubtitle: {
    color: '#9da3b4',
    fontSize: 14,
    textAlign: 'center',
    lineHeight: 20,
  },
  bottomNote: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    backgroundColor: '#1a1a2e',
    borderTopWidth: 1,
    borderTopColor: '#252540',
    padding: 12,
    alignItems: 'center',
  },
  bottomNoteText: {
    color: '#5c6275',
    fontSize: 12,
  },
});
