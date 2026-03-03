import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  FlatList,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  ActivityIndicator,
  RefreshControl,
  Alert,
} from 'react-native';
import { StackNavigationProp } from '@react-navigation/stack';
import * as Location from 'expo-location';
import { meetingsApi } from '../api/meetings';
import { Meeting, NearbyMeeting, HomeStackParamList } from '../types';

type HomeScreenNavigationProp = StackNavigationProp<HomeStackParamList, 'MeetingList'>;

interface Props {
  navigation: HomeScreenNavigationProp;
}

const MEETING_TYPE_COLORS: Record<string, string> = {
  AA: '#4f8ef7',
  NA: '#7c6ef7',
  CA: '#f7a94f',
  OA: '#4ff7c0',
  GA: '#f74f4f',
  OTHER: '#9da3b4',
};

function formatMeetingTime(dateString: string): string {
  try {
    const date = new Date(dateString);
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return dateString;
  }
}

function formatDistance(km?: number): string {
  if (km === undefined || km === null) return '';
  if (km < 1) return `${Math.round(km * 1000)}m away`;
  return `${km.toFixed(1)}km away`;
}

function MeetingCard({
  meeting,
  onPress,
}: {
  meeting: NearbyMeeting;
  onPress: () => void;
}) {
  const typeColor = MEETING_TYPE_COLORS[meeting.type] || MEETING_TYPE_COLORS.OTHER;

  return (
    <TouchableOpacity style={styles.card} onPress={onPress} activeOpacity={0.8}>
      <View style={styles.cardHeader}>
        <View style={[styles.typeBadge, { backgroundColor: typeColor + '22', borderColor: typeColor }]}>
          <Text style={[styles.typeText, { color: typeColor }]}>{meeting.type}</Text>
        </View>
        {meeting.distance_km !== undefined && (
          <Text style={styles.distanceText}>{formatDistance(meeting.distance_km)}</Text>
        )}
      </View>

      <Text style={styles.meetingName} numberOfLines={2}>
        {meeting.name}
      </Text>

      <Text style={styles.addressText} numberOfLines={1}>
        {meeting.address}
      </Text>

      {meeting.next_instance && (
        <View style={styles.nextMeetingRow}>
          <View style={styles.nextMeetingDot} />
          <Text style={styles.nextMeetingText}>
            Next: {formatMeetingTime(meeting.next_instance.start_time)}
          </Text>
        </View>
      )}

      <View style={styles.cardFooter}>
        <Text style={styles.tapToView}>Tap to view details</Text>
        <Text style={styles.chevron}>›</Text>
      </View>
    </TouchableOpacity>
  );
}

export default function HomeScreen({ navigation }: Props) {
  const [meetings, setMeetings] = useState<NearbyMeeting[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [usingFallback, setUsingFallback] = useState(false);

  const loadMeetings = useCallback(async (isRefresh = false) => {
    if (isRefresh) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }

    setLocationError(null);

    try {
      // Try to get GPS location first
      let latitude: number | null = null;
      let longitude: number | null = null;

      const { status } = await Location.requestForegroundPermissionsAsync();
      if (status === 'granted') {
        try {
          const loc = await Location.getCurrentPositionAsync({
            accuracy: Location.Accuracy.Balanced,
          });
          latitude = loc.coords.latitude;
          longitude = loc.coords.longitude;
        } catch (locError) {
          console.warn('Location fetch failed:', locError);
        }
      }

      if (latitude !== null && longitude !== null) {
        setUsingFallback(false);
        const nearby = await meetingsApi.getNearby({ latitude, longitude, radius_km: 25 });
        setMeetings(nearby);
      } else {
        // Fallback: load all meetings
        setUsingFallback(true);
        const all = await meetingsApi.listMeetings();
        setMeetings(all as NearbyMeeting[]);
      }
    } catch (error: any) {
      const message = error?.response?.data?.detail || 'Failed to load meetings.';
      Alert.alert('Error', typeof message === 'string' ? message : 'Failed to load meetings.');
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadMeetings();
  }, [loadMeetings]);

  const renderMeeting = ({ item }: { item: NearbyMeeting }) => (
    <MeetingCard
      meeting={item}
      onPress={() => navigation.navigate('MeetingDetail', { meeting: item as Meeting })}
    />
  );

  const renderEmpty = () => (
    <View style={styles.emptyContainer}>
      <Text style={styles.emptyIcon}>O</Text>
      <Text style={styles.emptyTitle}>No meetings found</Text>
      <Text style={styles.emptySubtitle}>
        {usingFallback
          ? 'No meetings are available yet.'
          : 'No meetings found within 25km of your location.'}
      </Text>
      <TouchableOpacity style={styles.retryButton} onPress={() => loadMeetings()}>
        <Text style={styles.retryButtonText}>Retry</Text>
      </TouchableOpacity>
    </View>
  );

  if (isLoading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color="#4f8ef7" />
          <Text style={styles.loadingText}>Finding nearby meetings...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.headerBar}>
        <Text style={styles.headerTitle}>Nearby Meetings</Text>
        {usingFallback && (
          <View style={styles.fallbackBadge}>
            <Text style={styles.fallbackBadgeText}>All meetings</Text>
          </View>
        )}
      </View>

      {usingFallback && (
        <View style={styles.locationBanner}>
          <Text style={styles.locationBannerText}>
            Location unavailable — showing all meetings
          </Text>
        </View>
      )}

      <FlatList
        data={meetings}
        renderItem={renderMeeting}
        keyExtractor={(item) => item.id}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
        ListEmptyComponent={renderEmpty}
        refreshControl={
          <RefreshControl
            refreshing={isRefreshing}
            onRefresh={() => loadMeetings(true)}
            tintColor="#4f8ef7"
            colors={['#4f8ef7']}
          />
        }
      />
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
  fallbackBadge: {
    backgroundColor: '#35354a',
    borderRadius: 6,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  fallbackBadgeText: {
    color: '#9da3b4',
    fontSize: 12,
  },
  locationBanner: {
    backgroundColor: '#2a2a1e',
    borderBottomWidth: 1,
    borderBottomColor: '#45452e',
    paddingHorizontal: 20,
    paddingVertical: 10,
  },
  locationBannerText: {
    color: '#c4a84f',
    fontSize: 13,
  },
  listContent: {
    padding: 16,
    paddingBottom: 32,
    flexGrow: 1,
  },
  card: {
    backgroundColor: '#252540',
    borderRadius: 14,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: '#35354a',
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 10,
  },
  typeBadge: {
    borderRadius: 6,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderWidth: 1,
  },
  typeText: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 1,
  },
  distanceText: {
    color: '#9da3b4',
    fontSize: 13,
  },
  meetingName: {
    fontSize: 17,
    fontWeight: '700',
    color: '#ffffff',
    marginBottom: 6,
    lineHeight: 22,
  },
  addressText: {
    color: '#9da3b4',
    fontSize: 14,
    marginBottom: 10,
  },
  nextMeetingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  nextMeetingDot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
    backgroundColor: '#4caf50',
    marginRight: 8,
  },
  nextMeetingText: {
    color: '#4caf50',
    fontSize: 13,
    fontWeight: '600',
  },
  cardFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderTopWidth: 1,
    borderTopColor: '#35354a',
    paddingTop: 10,
  },
  tapToView: {
    color: '#5c6275',
    fontSize: 13,
  },
  chevron: {
    color: '#4f8ef7',
    fontSize: 20,
    fontWeight: '300',
  },
  loadingContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 16,
  },
  loadingText: {
    color: '#9da3b4',
    fontSize: 15,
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
    marginBottom: 16,
    fontWeight: '800',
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
    marginBottom: 24,
  },
  retryButton: {
    backgroundColor: '#4f8ef7',
    borderRadius: 10,
    paddingHorizontal: 24,
    paddingVertical: 12,
  },
  retryButtonText: {
    color: '#ffffff',
    fontWeight: '700',
    fontSize: 15,
  },
});
