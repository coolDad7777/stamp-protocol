import React, { useState } from 'react';
import {
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  ScrollView,
  Alert,
  ActivityIndicator,
} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useAuth } from '../context/AuthContext';
import { STORAGE_KEYS } from '../api/client';
import { LocalStamp } from '../types';

function formatJoinDate(dateString?: string): string {
  if (!dateString) return 'Unknown';
  try {
    const date = new Date(dateString);
    return date.toLocaleDateString([], { year: 'numeric', month: 'long', day: 'numeric' });
  } catch {
    return dateString;
  }
}

export default function ProfileScreen() {
  const { user, logout } = useAuth();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [stampCount, setStampCount] = useState<number | null>(null);
  const [validStampCount, setValidStampCount] = useState<number | null>(null);

  React.useEffect(() => {
    loadStampStats();
  }, []);

  const loadStampStats = async () => {
    try {
      const stored = await AsyncStorage.getItem(STORAGE_KEYS.STAMPS);
      const stamps: LocalStamp[] = stored ? JSON.parse(stored) : [];
      setStampCount(stamps.length);
      const now = new Date();
      const valid = stamps.filter((s) => new Date(s.expires_at) > now).length;
      setValidStampCount(valid);
    } catch {
      setStampCount(0);
      setValidStampCount(0);
    }
  };

  const handleLogout = () => {
    Alert.alert(
      'Log Out',
      'Are you sure you want to log out? Your stamps are saved on this device.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Log Out',
          style: 'destructive',
          onPress: async () => {
            setIsLoggingOut(true);
            try {
              await logout();
            } catch (error) {
              Alert.alert('Error', 'Failed to log out. Please try again.');
              setIsLoggingOut(false);
            }
          },
        },
      ]
    );
  };

  const handleClearStamps = () => {
    Alert.alert(
      'Clear All Stamps',
      'This will permanently delete all your saved stamps from this device. This cannot be undone.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Clear All',
          style: 'destructive',
          onPress: async () => {
            try {
              await AsyncStorage.setItem(STORAGE_KEYS.STAMPS, JSON.stringify([]));
              setStampCount(0);
              setValidStampCount(0);
              Alert.alert('Cleared', 'All stamps have been removed from your device.');
            } catch {
              Alert.alert('Error', 'Failed to clear stamps.');
            }
          },
        },
      ]
    );
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.headerBar}>
        <Text style={styles.headerTitle}>Profile</Text>
      </View>

      <ScrollView
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        {/* Avatar and name */}
        <View style={styles.avatarSection}>
          <View style={styles.avatar}>
            <Text style={styles.avatarText}>
              {user?.username?.charAt(0).toUpperCase() || 'U'}
            </Text>
          </View>
          <Text style={styles.username}>{user?.username || 'Unknown User'}</Text>
          <Text style={styles.email}>{user?.email || ''}</Text>
          <Text style={styles.joinDate}>Member since {formatJoinDate(user?.created_at)}</Text>
        </View>

        {/* Stamp stats */}
        <View style={styles.statsRow}>
          <View style={styles.statBlock}>
            <Text style={styles.statNumber}>{stampCount ?? '—'}</Text>
            <Text style={styles.statLabel}>Total Stamps</Text>
          </View>
          <View style={styles.statDivider} />
          <View style={styles.statBlock}>
            <Text style={[styles.statNumber, { color: '#4caf50' }]}>
              {validStampCount ?? '—'}
            </Text>
            <Text style={styles.statLabel}>Valid</Text>
          </View>
          <View style={styles.statDivider} />
          <View style={styles.statBlock}>
            <Text style={styles.statNumber}>
              {stampCount !== null && validStampCount !== null
                ? stampCount - validStampCount
                : '—'}
            </Text>
            <Text style={styles.statLabel}>Expired</Text>
          </View>
        </View>

        {/* Account section */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Account</Text>

          <View style={styles.infoCard}>
            <View style={styles.infoRow}>
              <Text style={styles.infoLabel}>Username</Text>
              <Text style={styles.infoValue}>{user?.username}</Text>
            </View>
            <View style={styles.infoRow}>
              <Text style={styles.infoLabel}>Email</Text>
              <Text style={styles.infoValue}>{user?.email}</Text>
            </View>
            <View style={[styles.infoRow, styles.infoRowLast]}>
              <Text style={styles.infoLabel}>User ID</Text>
              <Text style={[styles.infoValue, styles.monoValue]} numberOfLines={1}>
                {user?.id?.slice(0, 16)}...
              </Text>
            </View>
          </View>
        </View>

        {/* Privacy section */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Privacy</Text>

          <View style={styles.infoCard}>
            <View style={styles.privacyRow}>
              <View style={styles.privacyCheck}>
                <Text style={styles.privacyCheckText}>✓</Text>
              </View>
              <View style={styles.privacyContent}>
                <Text style={styles.privacyTitle}>Attendance stays private</Text>
                <Text style={styles.privacyDesc}>Meeting organizers cannot identify you</Text>
              </View>
            </View>
            <View style={styles.privacyRow}>
              <View style={styles.privacyCheck}>
                <Text style={styles.privacyCheckText}>✓</Text>
              </View>
              <View style={styles.privacyContent}>
                <Text style={styles.privacyTitle}>Stamps stored locally</Text>
                <Text style={styles.privacyDesc}>Your stamps live only on this device</Text>
              </View>
            </View>
            <View style={[styles.privacyRow, styles.privacyRowLast]}>
              <View style={styles.privacyCheck}>
                <Text style={styles.privacyCheckText}>✓</Text>
              </View>
              <View style={styles.privacyContent}>
                <Text style={styles.privacyTitle}>Cryptographic verification</Text>
                <Text style={styles.privacyDesc}>Stamps can't be forged or reused</Text>
              </View>
            </View>
          </View>
        </View>

        {/* Data management */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Data</Text>

          <TouchableOpacity
            style={styles.dangerButton}
            onPress={handleClearStamps}
            activeOpacity={0.8}
          >
            <Text style={styles.dangerButtonText}>Clear All Stamps</Text>
          </TouchableOpacity>
        </View>

        {/* Logout */}
        <TouchableOpacity
          style={[styles.logoutButton, isLoggingOut && styles.logoutButtonDisabled]}
          onPress={handleLogout}
          disabled={isLoggingOut}
          activeOpacity={0.85}
        >
          {isLoggingOut ? (
            <ActivityIndicator color="#e05c5c" size="small" />
          ) : (
            <Text style={styles.logoutButtonText}>Log Out</Text>
          )}
        </TouchableOpacity>

        <Text style={styles.versionText}>STAMP Protocol v1.0.0</Text>
      </ScrollView>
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
    borderBottomWidth: 1,
    borderBottomColor: '#252540',
  },
  headerTitle: {
    fontSize: 22,
    fontWeight: '800',
    color: '#ffffff',
  },
  scrollContent: {
    padding: 20,
    paddingBottom: 40,
  },
  avatarSection: {
    alignItems: 'center',
    marginBottom: 24,
    paddingTop: 16,
  },
  avatar: {
    width: 80,
    height: 80,
    borderRadius: 40,
    backgroundColor: '#4f8ef7',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 14,
    shadowColor: '#4f8ef7',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 10,
    elevation: 6,
  },
  avatarText: {
    color: '#ffffff',
    fontSize: 32,
    fontWeight: '800',
  },
  username: {
    fontSize: 22,
    fontWeight: '800',
    color: '#ffffff',
    marginBottom: 4,
  },
  email: {
    color: '#9da3b4',
    fontSize: 14,
    marginBottom: 4,
  },
  joinDate: {
    color: '#5c6275',
    fontSize: 13,
  },
  statsRow: {
    flexDirection: 'row',
    backgroundColor: '#252540',
    borderRadius: 14,
    padding: 16,
    marginBottom: 24,
    borderWidth: 1,
    borderColor: '#35354a',
  },
  statBlock: {
    flex: 1,
    alignItems: 'center',
  },
  statNumber: {
    color: '#ffffff',
    fontSize: 24,
    fontWeight: '800',
    marginBottom: 4,
  },
  statLabel: {
    color: '#9da3b4',
    fontSize: 12,
    letterSpacing: 0.3,
  },
  statDivider: {
    width: 1,
    backgroundColor: '#35354a',
    marginVertical: 4,
  },
  section: {
    marginBottom: 20,
  },
  sectionTitle: {
    fontSize: 12,
    fontWeight: '700',
    color: '#5c6275',
    letterSpacing: 1,
    textTransform: 'uppercase',
    marginBottom: 10,
  },
  infoCard: {
    backgroundColor: '#252540',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#35354a',
    overflow: 'hidden',
  },
  infoRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 13,
    borderBottomWidth: 1,
    borderBottomColor: '#35354a',
  },
  infoRowLast: {
    borderBottomWidth: 0,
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
  monoValue: {
    fontFamily: 'monospace',
    fontSize: 12,
    color: '#9da3b4',
  },
  privacyRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 13,
    borderBottomWidth: 1,
    borderBottomColor: '#35354a',
    gap: 12,
  },
  privacyRowLast: {
    borderBottomWidth: 0,
  },
  privacyCheck: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: 'rgba(76, 175, 80, 0.2)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  privacyCheckText: {
    color: '#4caf50',
    fontSize: 12,
    fontWeight: '700',
  },
  privacyContent: {
    flex: 1,
  },
  privacyTitle: {
    color: '#ffffff',
    fontSize: 14,
    fontWeight: '600',
    marginBottom: 2,
  },
  privacyDesc: {
    color: '#9da3b4',
    fontSize: 12,
  },
  dangerButton: {
    backgroundColor: '#252540',
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
    borderWidth: 1.5,
    borderColor: 'rgba(224, 92, 92, 0.4)',
  },
  dangerButtonText: {
    color: '#e05c5c',
    fontSize: 15,
    fontWeight: '600',
  },
  logoutButton: {
    backgroundColor: 'transparent',
    borderRadius: 12,
    paddingVertical: 16,
    alignItems: 'center',
    borderWidth: 1.5,
    borderColor: 'rgba(224, 92, 92, 0.5)',
    marginBottom: 20,
    marginTop: 4,
  },
  logoutButtonDisabled: {
    opacity: 0.6,
  },
  logoutButtonText: {
    color: '#e05c5c',
    fontSize: 16,
    fontWeight: '700',
  },
  versionText: {
    color: '#35354a',
    fontSize: 12,
    textAlign: 'center',
  },
});
