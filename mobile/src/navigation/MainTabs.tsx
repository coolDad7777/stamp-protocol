import React from 'react';
import { Text, View, StyleSheet } from 'react-native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { createNativeStackNavigator } from '@react-navigation/native-stack';

import HomeScreen from '../screens/HomeScreen';
import MeetingDetailScreen from '../screens/MeetingDetailScreen';
import CheckInScreen from '../screens/CheckInScreen';
import StampsScreen from '../screens/StampsScreen';
import StampDetailScreen from '../screens/StampDetailScreen';
import ProfileScreen from '../screens/ProfileScreen';

import {
  MainTabParamList,
  HomeStackParamList,
  StampsStackParamList,
} from '../types';

function TabIcon({ label, focused, color }: { label: string; focused: boolean; color: string }) {
  const icons: Record<string, string> = { Meetings: 'H', Stamps: 'S', Profile: 'P' };
  return (
    <View style={tabIconStyles.container}>
      <View style={[tabIconStyles.iconBox, focused && tabIconStyles.iconBoxActive]}>
        <Text style={[tabIconStyles.iconText, { color }]}>{icons[label] ?? '?'}</Text>
      </View>
    </View>
  );
}

const tabIconStyles = StyleSheet.create({
  container: { alignItems: 'center', justifyContent: 'center' },
  iconBox: { width: 32, height: 32, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  iconBoxActive: { backgroundColor: 'rgba(79, 142, 247, 0.15)' },
  iconText: { fontSize: 14, fontWeight: '800' },
});

const HomeStack = createNativeStackNavigator<HomeStackParamList>();

function HomeStackNavigator() {
  return (
    <HomeStack.Navigator
      screenOptions={{
        headerStyle: { backgroundColor: '#1a1a2e' },
        headerTintColor: '#4f8ef7',
        headerTitleStyle: { color: '#ffffff', fontWeight: '700' },
        contentStyle: { backgroundColor: '#1a1a2e' },
      }}
    >
      <HomeStack.Screen name="MeetingList" component={HomeScreen} options={{ headerShown: false }} />
      <HomeStack.Screen name="MeetingDetail" component={MeetingDetailScreen} options={{ title: 'Meeting Details' }} />
      <HomeStack.Screen name="CheckIn" component={CheckInScreen} options={{ title: 'Check In' }} />
    </HomeStack.Navigator>
  );
}

const StampsStack = createNativeStackNavigator<StampsStackParamList>();

function StampsStackNavigator() {
  return (
    <StampsStack.Navigator
      screenOptions={{
        headerStyle: { backgroundColor: '#1a1a2e' },
        headerTintColor: '#4f8ef7',
        headerTitleStyle: { color: '#ffffff', fontWeight: '700' },
        contentStyle: { backgroundColor: '#1a1a2e' },
      }}
    >
      <StampsStack.Screen name="StampList" component={StampsScreen} options={{ headerShown: false }} />
      <StampsStack.Screen name="StampDetail" component={StampDetailScreen} options={{ title: 'Attendance Stamp' }} />
    </StampsStack.Navigator>
  );
}

const Tab = createBottomTabNavigator<MainTabParamList>();

export default function MainTabs() {
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarStyle: {
          backgroundColor: '#1a1a2e',
          borderTopColor: '#252540',
          borderTopWidth: 1,
          height: 60,
          paddingBottom: 8,
          paddingTop: 4,
        },
        tabBarActiveTintColor: '#4f8ef7',
        tabBarInactiveTintColor: '#5c6275',
        tabBarLabelStyle: { fontSize: 11, fontWeight: '600', marginTop: 2 },
        tabBarIcon: ({ focused, color }) => (
          <TabIcon label={route.name} focused={focused} color={color} />
        ),
      })}
    >
      <Tab.Screen name="Home" component={HomeStackNavigator} options={{ tabBarLabel: 'Meetings' }} />
      <Tab.Screen name="Stamps" component={StampsStackNavigator} options={{ tabBarLabel: 'Stamps' }} />
      <Tab.Screen name="Profile" component={ProfileScreen} options={{ tabBarLabel: 'Profile' }} />
    </Tab.Navigator>
  );
}
