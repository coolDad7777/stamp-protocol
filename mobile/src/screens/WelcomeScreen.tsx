import React from 'react';
import {
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  StatusBar,
} from 'react-native';
import { StackNavigationProp } from '@react-navigation/stack';
import { RootStackParamList } from '../types';

type WelcomeScreenNavigationProp = StackNavigationProp<RootStackParamList, 'Welcome'>;

interface Props {
  navigation: WelcomeScreenNavigationProp;
}

export default function WelcomeScreen({ navigation }: Props) {
  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" backgroundColor="#1a1a2e" />

      <View style={styles.heroSection}>
        <View style={styles.logoContainer}>
          <Text style={styles.logoIcon}>S</Text>
        </View>
        <Text style={styles.appName}>STAMP</Text>
        <Text style={styles.appSubtitle}>Protocol</Text>
        <Text style={styles.tagline}>
          Privacy-preserving attendance verification for recovery meetings
        </Text>
      </View>

      <View style={styles.featuresSection}>
        <FeatureRow icon="checkmark" text="Check in to nearby AA/NA meetings" />
        <FeatureRow icon="shield" text="Generate privacy-preserving stamps" />
        <FeatureRow icon="person" text="Share proof with your sponsor" />
      </View>

      <View style={styles.buttonSection}>
        <TouchableOpacity
          style={styles.primaryButton}
          onPress={() => navigation.navigate('Login')}
          activeOpacity={0.85}
        >
          <Text style={styles.primaryButtonText}>Log In</Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.secondaryButton}
          onPress={() => navigation.navigate('Register')}
          activeOpacity={0.85}
        >
          <Text style={styles.secondaryButtonText}>Create Account</Text>
        </TouchableOpacity>

        <Text style={styles.privacyNote}>
          Your identity is never shared with meeting organizers.
        </Text>
      </View>
    </SafeAreaView>
  );
}

function FeatureRow({ icon, text }: { icon: string; text: string }) {
  const icons: Record<string, string> = {
    checkmark: '\u2713',
    shield: '\u25A0',
    person: '\u25CF',
  };
  return (
    <View style={styles.featureRow}>
      <View style={styles.featureIcon}>
        <Text style={styles.featureIconText}>{icons[icon] || '\u2022'}</Text>
      </View>
      <Text style={styles.featureText}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#1a1a2e',
  },
  heroSection: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 32,
    paddingTop: 40,
  },
  logoContainer: {
    width: 80,
    height: 80,
    borderRadius: 20,
    backgroundColor: '#4f8ef7',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 20,
    shadowColor: '#4f8ef7',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.4,
    shadowRadius: 12,
    elevation: 8,
  },
  logoIcon: {
    fontSize: 42,
    fontWeight: '800',
    color: '#ffffff',
    letterSpacing: -1,
  },
  appName: {
    fontSize: 38,
    fontWeight: '800',
    color: '#ffffff',
    letterSpacing: 4,
  },
  appSubtitle: {
    fontSize: 18,
    fontWeight: '300',
    color: '#8ab4f8',
    letterSpacing: 8,
    marginTop: 4,
    marginBottom: 20,
  },
  tagline: {
    fontSize: 15,
    color: '#9da3b4',
    textAlign: 'center',
    lineHeight: 22,
  },
  featuresSection: {
    paddingHorizontal: 32,
    paddingVertical: 24,
  },
  featureRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginVertical: 8,
  },
  featureIcon: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: 'rgba(79, 142, 247, 0.2)',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  featureIconText: {
    color: '#4f8ef7',
    fontSize: 13,
    fontWeight: '700',
  },
  featureText: {
    color: '#c4cad8',
    fontSize: 14,
    flex: 1,
  },
  buttonSection: {
    paddingHorizontal: 24,
    paddingBottom: 32,
  },
  primaryButton: {
    backgroundColor: '#4f8ef7',
    borderRadius: 12,
    paddingVertical: 16,
    alignItems: 'center',
    marginBottom: 12,
    shadowColor: '#4f8ef7',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 6,
  },
  primaryButtonText: {
    color: '#ffffff',
    fontSize: 16,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  secondaryButton: {
    borderRadius: 12,
    paddingVertical: 16,
    alignItems: 'center',
    borderWidth: 1.5,
    borderColor: 'rgba(79, 142, 247, 0.5)',
    marginBottom: 24,
  },
  secondaryButtonText: {
    color: '#8ab4f8',
    fontSize: 16,
    fontWeight: '600',
    letterSpacing: 0.5,
  },
  privacyNote: {
    color: '#5c6275',
    fontSize: 12,
    textAlign: 'center',
    lineHeight: 18,
  },
});
