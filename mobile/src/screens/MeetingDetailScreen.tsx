import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  ScrollView,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { StackNavigationProp } from '@react-navigation/stack';
import { RouteProp } from '@react-navigation/native';
import * as Location from 'expo-location';
import { meetingsApi } from '../api/meetings';
import { Meeting, MeetingInstance, HomeStackParamList } from '../types';

type MeetingDetailNavigationProp = StackNavigationProp<HomeStackParamList, 'MeetingDetail'>;
type MeetingDetailRouteProp = RouteProp<HomeStackParamList, 'MeetingDetail'>;

interface Props {
  navigation: MeetingDetailNavigationProp;
  route: MeetingDetailRouteProp;
}

const MEETING_TYPE_COLORS: Record<string, string> = {
  AA: '#4f8ef7',
  NA: '#7c6ef7',
  CA: '#f7a94f',
  OA: '#4ff7c0',
  GA: '#f74f4f',
  OTHER: '#9da3b4',
};

function formatDateTime(dateString: string): string {
  try {
    const date = new Date(dateString);
    return date.toLocaleString([], {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return dateString;
  }
}

function formatTime(dateString: string): string {
  try {
    const date = new Date(dateString);
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return dateString;
  }
}

function InstanceCard({ instance }: { instance: MeetingInstance }) {
  const isActive = instance.is_active;
  return (
    <View style={[styles.instanceCard, isActive && styles.instanceCardActive]}>
      <View style={styles.instanceRow}>
        <View>
          <Text style={styles.instanceTime}>
            {formatTime(instance.start_time)} – {formatTime(instance.end_time)}
          </Text>
          <Text style={styles.instanceDate}>{formatDateTime(instance.start_time)}</Text>
        </View>
        {isActive && (
          <View style={styles.activeBadge}>
            <View style={styles.activeDot} />
            <Text style={styles.activeText}>Active</Text>
          </View>
        )}
      </View>
    </View>
  );
}

export default function MeetingDetailScreen({ navigation, route }: Props) {
  const { meeting } = route.params;
  const [instances, setInstances] = useState<MeetingInstance[]>([]);
  const [isLoadingInstances, setIsLoadingInstances] = useState(true);
  const [isCheckingIn, setIsCheckingIn] = useState(false);
  const typeColor = MEETING_TYPE_COLORS[meeting.type] || MEETING_TYPE_COLORS.OTHER;

  useEffect(() => {
    navigation.setOptions({ title: meeting.name });
    loadInstances();
  }, []);

  const loadInstances = async () => {
    try {
      const data = await meetingsApi.getMeetingInstances(meeting.id);
      setInstances(data);
    } catch (error) {
      console.warn('Failed to load instances:', error);
    } finally {
      setIsLoadingInstances(false);
    }
  };

  const handleCheckIn = async () => {
    setIsCheckingIn(true);

    try {
      const { status } = await Location.requestForegroundPermissionsAsync();
      if (status !== 'granted') {
        Alert.alert(
          'Location Required',
          'STAMP Protocol needs your location to verify you are at the meeting. Please enable location access in Settings.',
          [{ text: 'OK' }]
        );
        setIsCheckingIn(false);
        return;
      }

      const loc = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.High,
      });

      const checkInData = await meetingsApi.checkIn(
        meeting.id,
        loc.coords.latitude,
        loc.coords.longitude
      );

      navigation.navigate('CheckIn', { checkInData, meetingId: meeting.id });
    } catch (error: any) {
      const detail = error?.response?.data?.detail;
      let message = 'Check-in failed. You may not be close enough to the meeting location.';
      if (typeof detail === 'string') {
        message = detail;
      }
      Alert.alert('Check-In Failed', message);
    } finally {
      setIsCheckingIn(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        {/* Meeting header */}
        <View style={styles.meetingHeader}>
          <View style={[styles.typeBadge, { backgroundColor: typeColor + '22', borderColor: typeColor }]}>
            <Text style={[styles.typeText, { color: typeColor }]}>{meeting.type}</Text>
          </View>
          <Text style={styles.meetingName}>{meeting.name}</Text>
          <Text style={styles.addressText}>{meeting.address}</Text>
        </View>

        {/* Description */}
        {meeting.description ? (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>About</Text>
            <Text style={styles.descriptionText}>{meeting.description}</Text>
          </View>
        ) : null}

        {/* Location info */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Location</Text>
          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Address</Text>
            <Text style={styles.infoValue}>{meeting.address}</Text>
          </View>
          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Coordinates</Text>
            <Text style={styles.infoValue}>
              {meeting.latitude.toFixed(5)}, {meeting.longitude.toFixed(5)}
            </Text>
          </View>
        </View>

        {/* Upcoming instances */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Upcoming Sessions</Text>
          {isLoadingInstances ? (
            <ActivityIndicator color="#4f8ef7" style={{ marginTop: 12 }} />
          ) : instances.length === 0 ? (
            <Text style={styles.noInstancesText}>No upcoming sessions scheduled.</Text>
          ) : (
            instances.slice(0, 5).map((instance) => (
              <InstanceCard key={instance.id} instance={instance} />
            ))
          )}
        </View>

        {/* Privacy note */}
        <View style={styles.privacyNote}>
          <Text style={styles.privacyNoteText}>
            Your location is only used to verify you are within range of the meeting. It is not stored or shared.
          </Text>
        </View>
      </ScrollView>

      {/* Check in button pinned to bottom */}
      <View style={styles.bottomBar}>
        <TouchableOpacity
          style={[styles.checkInButton, isCheckingIn && styles.checkInButtonDisabled]}
          onPress={handleCheckIn}
          disabled={isCheckingIn}
          activeOpacity={0.85}
        >
          {isCheckingIn ? (
            <View style={styles.checkInButtonContent}>
              <ActivityIndicator color="#ffffff" size="small" />
              <Text style={styles.checkInButtonText}>Getting location...</Text>
            </View>
          ) : (
            <Text style={styles.checkInButtonText}>Check In to This Meeting</Text>
          )}
        </TouchableOpacity>
      </View>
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
  meetingHeader: {
    marginBottom: 24,
  },
  typeBadge: {
    alignSelf: 'flex-start',
    borderRadius: 6,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderWidth: 1,
    marginBottom: 12,
  },
  typeText: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 1,
  },
  meetingName: {
    fontSize: 26,
    fontWeight: '800',
    color: '#ffffff',
    marginBottom: 8,
    lineHeight: 32,
  },
  addressText: {
    color: '#9da3b4',
    fontSize: 15,
    lineHeight: 22,
  },
  section: {
    marginBottom: 24,
  },
  sectionTitle: {
    fontSize: 13,
    fontWeight: '700',
    color: '#5c6275',
    letterSpacing: 1,
    textTransform: 'uppercase',
    marginBottom: 12,
  },
  descriptionText: {
    color: '#c4cad8',
    fontSize: 15,
    lineHeight: 22,
  },
  infoRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#252540',
  },
  infoLabel: {
    color: '#9da3b4',
    fontSize: 14,
  },
  infoValue: {
    color: '#ffffff',
    fontSize: 14,
    fontWeight: '500',
    maxWidth: '60%',
    textAlign: 'right',
  },
  instanceCard: {
    backgroundColor: '#252540',
    borderRadius: 10,
    padding: 14,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: '#35354a',
  },
  instanceCardActive: {
    borderColor: '#4caf50',
    backgroundColor: '#1e2e1e',
  },
  instanceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  instanceTime: {
    color: '#ffffff',
    fontSize: 15,
    fontWeight: '600',
  },
  instanceDate: {
    color: '#9da3b4',
    fontSize: 13,
    marginTop: 3,
  },
  activeBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: 'rgba(76, 175, 80, 0.15)',
    borderRadius: 6,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  activeDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: '#4caf50',
    marginRight: 6,
  },
  activeText: {
    color: '#4caf50',
    fontSize: 12,
    fontWeight: '700',
  },
  noInstancesText: {
    color: '#5c6275',
    fontSize: 14,
    fontStyle: 'italic',
  },
  privacyNote: {
    backgroundColor: '#1e2030',
    borderRadius: 10,
    padding: 14,
    borderWidth: 1,
    borderColor: '#35354a',
    marginTop: 8,
  },
  privacyNoteText: {
    color: '#5c6275',
    fontSize: 13,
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
  checkInButton: {
    backgroundColor: '#4f8ef7',
    borderRadius: 12,
    paddingVertical: 16,
    alignItems: 'center',
    shadowColor: '#4f8ef7',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.35,
    shadowRadius: 10,
    elevation: 8,
  },
  checkInButtonDisabled: {
    opacity: 0.65,
  },
  checkInButtonContent: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  checkInButtonText: {
    color: '#ffffff',
    fontSize: 16,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
});
