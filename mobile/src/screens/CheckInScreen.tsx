import React, { useState } from 'react';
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
import AsyncStorage from '@react-native-async-storage/async-storage';
import { stampsApi } from '../api/stamps';
import { HomeStackParamList, LocalStamp } from '../types';
import { STORAGE_KEYS } from '../api/client';

type CheckInNavigationProp = StackNavigationProp<HomeStackParamList, 'CheckIn'>;
type CheckInRouteProp = RouteProp<HomeStackParamList, 'CheckIn'>;

interface Props {
  navigation: CheckInNavigationProp;
  route: CheckInRouteProp;
}

function formatTime(dateString: string): string {
  try {
    const date = new Date(dateString);
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return dateString;
  }
}

function formatDuration(start: string, end: string): string {
  try {
    const startDate = new Date(start);
    const endDate = new Date(end);
    const diffMs = endDate.getTime() - startDate.getTime();
    const diffMins = Math.round(diffMs / 60000);
    if (diffMins < 60) return `${diffMins} min`;
    const hours = Math.floor(diffMins / 60);
    const mins = diffMins % 60;
    return mins > 0 ? `${hours}h ${mins}m` : `${hours}h`;
  } catch {
    return '';
  }
}

export default function CheckInScreen({ navigation, route }: Props) {
  const { checkInData, meetingId } = route.params;
  const [isGeneratingStamp, setIsGeneratingStamp] = useState(false);
  const [isCheckingOut, setIsCheckingOut] = useState(false);
  const [stampGenerated, setStampGenerated] = useState(false);

  const handleGenerateStamp = async () => {
    setIsGeneratingStamp(true);

    try {
      const { status } = await Location.requestForegroundPermissionsAsync();
      if (status !== 'granted') {
        Alert.alert(
          'Location Required',
          'Your location is needed to generate a stamp that proves you were at the meeting.'
        );
        setIsGeneratingStamp(false);
        return;
      }

      const loc = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.High,
      });

      const stampData = await stampsApi.generate({
        meeting_instance_id: checkInData.instance_id,
        latitude: loc.coords.latitude,
        longitude: loc.coords.longitude,
      });

      // Cache stamp locally in AsyncStorage
      const localStamp: LocalStamp = {
        id: `stamp_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`,
        stamp_token: stampData.stamp_token,
        meeting_instance_id: checkInData.instance_id,
        meeting_name: stampData.meeting_name,
        geohash: stampData.geohash,
        expires_at: stampData.expires_at,
        generated_at: new Date().toISOString(),
      };

      // Load existing stamps, prepend new one
      const existing = await AsyncStorage.getItem(STORAGE_KEYS.STAMPS);
      const stamps: LocalStamp[] = existing ? JSON.parse(existing) : [];
      stamps.unshift(localStamp);
      await AsyncStorage.setItem(STORAGE_KEYS.STAMPS, JSON.stringify(stamps));

      setStampGenerated(true);

      Alert.alert(
        'Stamp Generated',
        'Your attendance stamp has been created and saved. Show it to your sponsor.',
        [
          {
            text: 'View Stamp',
            onPress: () => {
              // Navigate back to tabs, then the stamps screen will have it
              navigation.popToTop();
            },
          },
          { text: 'Stay Here', style: 'cancel' },
        ]
      );
    } catch (error: any) {
      const detail = error?.response?.data?.detail;
      let message = 'Failed to generate stamp. Please try again.';
      if (typeof detail === 'string') message = detail;
      Alert.alert('Stamp Generation Failed', message);
    } finally {
      setIsGeneratingStamp(false);
    }
  };

  const handleCheckOut = async () => {
    Alert.alert(
      'Check Out',
      'Are you sure you want to check out from this meeting?',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Check Out',
          style: 'destructive',
          onPress: async () => {
            setIsCheckingOut(true);
            try {
              const { status } = await Location.requestForegroundPermissionsAsync();
              if (status !== 'granted') {
                Alert.alert('Location Required', 'Location is needed to check out.');
                setIsCheckingOut(false);
                return;
              }

              const loc = await Location.getCurrentPositionAsync({
                accuracy: Location.Accuracy.Balanced,
              });

              await stampsApi.checkOut({
                meeting_instance_id: checkInData.instance_id,
                latitude: loc.coords.latitude,
                longitude: loc.coords.longitude,
              });

              Alert.alert('Checked Out', 'You have successfully checked out from the meeting.', [
                { text: 'OK', onPress: () => navigation.popToTop() },
              ]);
            } catch (error: any) {
              const detail = error?.response?.data?.detail;
              let message = 'Check-out failed. Please try again.';
              if (typeof detail === 'string') message = detail;
              Alert.alert('Check-Out Failed', message);
            } finally {
              setIsCheckingOut(false);
            }
          },
        },
      ]
    );
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        {/* Status indicator */}
        <View style={styles.statusSection}>
          <View style={styles.statusBadge}>
            <View style={styles.statusDot} />
            <Text style={styles.statusText}>Checked In</Text>
          </View>
        </View>

        {/* Meeting info card */}
        <View style={styles.meetingCard}>
          <Text style={styles.meetingCardLabel}>You are attending</Text>
          <Text style={styles.meetingCardName}>{checkInData.meeting_name}</Text>

          <View style={styles.divider} />

          <View style={styles.timeRow}>
            <View style={styles.timeBlock}>
              <Text style={styles.timeLabel}>Starts</Text>
              <Text style={styles.timeValue}>{formatTime(checkInData.start_time)}</Text>
            </View>
            <View style={styles.timeSeparator}>
              <Text style={styles.timeSeparatorText}>to</Text>
            </View>
            <View style={styles.timeBlock}>
              <Text style={styles.timeLabel}>Ends</Text>
              <Text style={styles.timeValue}>{formatTime(checkInData.end_time)}</Text>
            </View>
            <View style={styles.timeBlock}>
              <Text style={styles.timeLabel}>Duration</Text>
              <Text style={styles.timeValue}>
                {formatDuration(checkInData.start_time, checkInData.end_time)}
              </Text>
            </View>
          </View>

          <View style={styles.instanceIdRow}>
            <Text style={styles.instanceIdLabel}>Session ID</Text>
            <Text style={styles.instanceIdValue} numberOfLines={1}>
              {checkInData.instance_id.slice(0, 16)}...
            </Text>
          </View>
        </View>

        {/* What happens next */}
        <View style={styles.infoSection}>
          <Text style={styles.infoSectionTitle}>What to do next</Text>
          <View style={styles.stepRow}>
            <View style={styles.stepNumber}><Text style={styles.stepNumberText}>1</Text></View>
            <Text style={styles.stepText}>Attend the meeting</Text>
          </View>
          <View style={styles.stepRow}>
            <View style={styles.stepNumber}><Text style={styles.stepNumberText}>2</Text></View>
            <Text style={styles.stepText}>Generate your stamp when ready</Text>
          </View>
          <View style={styles.stepRow}>
            <View style={styles.stepNumber}><Text style={styles.stepNumberText}>3</Text></View>
            <Text style={styles.stepText}>Show the QR code to your sponsor</Text>
          </View>
        </View>

        {/* Stamp status */}
        {stampGenerated && (
          <View style={styles.stampGeneratedBanner}>
            <Text style={styles.stampGeneratedText}>
              Stamp generated and saved. View it in the Stamps tab.
            </Text>
          </View>
        )}
      </ScrollView>

      {/* Action buttons */}
      <View style={styles.bottomBar}>
        <TouchableOpacity
          style={[
            styles.generateButton,
            (isGeneratingStamp || stampGenerated) && styles.generateButtonDisabled,
          ]}
          onPress={handleGenerateStamp}
          disabled={isGeneratingStamp || stampGenerated}
          activeOpacity={0.85}
        >
          {isGeneratingStamp ? (
            <View style={styles.buttonContent}>
              <ActivityIndicator color="#ffffff" size="small" />
              <Text style={styles.generateButtonText}>Generating...</Text>
            </View>
          ) : (
            <Text style={styles.generateButtonText}>
              {stampGenerated ? 'Stamp Generated' : 'Generate Stamp'}
            </Text>
          )}
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.checkOutButton, isCheckingOut && styles.checkOutButtonDisabled]}
          onPress={handleCheckOut}
          disabled={isCheckingOut}
          activeOpacity={0.85}
        >
          {isCheckingOut ? (
            <View style={styles.buttonContent}>
              <ActivityIndicator color="#e05c5c" size="small" />
              <Text style={styles.checkOutButtonText}>Checking out...</Text>
            </View>
          ) : (
            <Text style={styles.checkOutButtonText}>Check Out</Text>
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
    paddingBottom: 160,
  },
  statusSection: {
    alignItems: 'center',
    marginBottom: 24,
    marginTop: 8,
  },
  statusBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: 'rgba(76, 175, 80, 0.15)',
    borderRadius: 20,
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: 'rgba(76, 175, 80, 0.4)',
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: '#4caf50',
    marginRight: 8,
  },
  statusText: {
    color: '#4caf50',
    fontSize: 15,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  meetingCard: {
    backgroundColor: '#252540',
    borderRadius: 16,
    padding: 20,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: '#35354a',
  },
  meetingCardLabel: {
    color: '#5c6275',
    fontSize: 13,
    marginBottom: 8,
    letterSpacing: 0.5,
  },
  meetingCardName: {
    color: '#ffffff',
    fontSize: 22,
    fontWeight: '800',
    lineHeight: 28,
    marginBottom: 16,
  },
  divider: {
    height: 1,
    backgroundColor: '#35354a',
    marginBottom: 16,
  },
  timeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 16,
  },
  timeBlock: {
    flex: 1,
    alignItems: 'center',
  },
  timeSeparator: {
    paddingHorizontal: 4,
  },
  timeSeparatorText: {
    color: '#5c6275',
    fontSize: 12,
  },
  timeLabel: {
    color: '#5c6275',
    fontSize: 11,
    letterSpacing: 0.5,
    marginBottom: 4,
    textTransform: 'uppercase',
  },
  timeValue: {
    color: '#ffffff',
    fontSize: 16,
    fontWeight: '700',
  },
  instanceIdRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: '#1a1a2e',
    borderRadius: 8,
    padding: 10,
  },
  instanceIdLabel: {
    color: '#5c6275',
    fontSize: 12,
    fontWeight: '600',
  },
  instanceIdValue: {
    color: '#9da3b4',
    fontSize: 12,
    fontFamily: 'monospace',
    maxWidth: '70%',
  },
  infoSection: {
    backgroundColor: '#252540',
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#35354a',
    gap: 12,
  },
  infoSectionTitle: {
    color: '#9da3b4',
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 0.5,
    textTransform: 'uppercase',
    marginBottom: 4,
  },
  stepRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  stepNumber: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: '#4f8ef7',
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepNumberText: {
    color: '#ffffff',
    fontSize: 12,
    fontWeight: '800',
  },
  stepText: {
    color: '#c4cad8',
    fontSize: 14,
  },
  stampGeneratedBanner: {
    backgroundColor: 'rgba(76, 175, 80, 0.1)',
    borderRadius: 10,
    padding: 14,
    borderWidth: 1,
    borderColor: 'rgba(76, 175, 80, 0.3)',
  },
  stampGeneratedText: {
    color: '#4caf50',
    fontSize: 14,
    textAlign: 'center',
    lineHeight: 20,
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
    gap: 10,
  },
  generateButton: {
    backgroundColor: '#4f8ef7',
    borderRadius: 12,
    paddingVertical: 15,
    alignItems: 'center',
    shadowColor: '#4f8ef7',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 6,
  },
  generateButtonDisabled: {
    opacity: 0.5,
  },
  generateButtonText: {
    color: '#ffffff',
    fontSize: 16,
    fontWeight: '700',
  },
  checkOutButton: {
    borderRadius: 12,
    paddingVertical: 15,
    alignItems: 'center',
    borderWidth: 1.5,
    borderColor: 'rgba(224, 92, 92, 0.5)',
  },
  checkOutButtonDisabled: {
    opacity: 0.5,
  },
  checkOutButtonText: {
    color: '#e05c5c',
    fontSize: 16,
    fontWeight: '600',
  },
  buttonContent: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
});
