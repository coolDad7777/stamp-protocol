// ─── Auth Types ────────────────────────────────────────────────────────────────

export interface User {
  id: string;
  username: string;
  email: string;
  created_at: string;
}

export interface AuthTokens {
  access_token: string;
  refresh_token: string;
}

export interface LoginResponse extends AuthTokens {
  user: User;
}

export interface RegisterResponse extends AuthTokens {
  user: User;
}

export interface RefreshResponse {
  access_token: string;
}

// ─── Meeting Types ──────────────────────────────────────────────────────────────

export type MeetingType = 'AA' | 'NA' | 'CA' | 'OA' | 'GA' | 'OTHER';

export interface Meeting {
  id: string;
  name: string;
  type: MeetingType;
  address: string;
  latitude: number;
  longitude: number;
  description?: string;
  created_at: string;
}

export interface MeetingInstance {
  id: string;
  meeting_id: string;
  meeting_name: string;
  start_time: string;
  end_time: string;
  is_active: boolean;
}

export interface NearbyMeeting extends Meeting {
  distance_km?: number;
  next_instance?: MeetingInstance;
}

export interface CheckInResponse {
  instance_id: string;
  meeting_name: string;
  start_time: string;
  end_time: string;
}

// ─── Stamp Types ────────────────────────────────────────────────────────────────

export interface Stamp {
  id: string;
  stamp_token: string;
  meeting_instance_id: string;
  meeting_name: string;
  geohash: string;
  expires_at: string;
  created_at: string;
  user_id?: string;
}

export interface GenerateStampResponse {
  stamp_token: string;
  expires_at: string;
  meeting_name: string;
  geohash: string;
}

export interface ValidateStampResponse {
  is_valid: boolean;
  meeting_id: string;
  user_id: string;
  expires_at: string;
}

export interface CheckOutResponse {
  message: string;
  stamp_id: string;
}

// ─── Local Storage Stamp (cached after generation) ─────────────────────────────

export interface LocalStamp {
  id: string;
  stamp_token: string;
  meeting_instance_id: string;
  meeting_name: string;
  geohash: string;
  expires_at: string;
  generated_at: string;
}

// ─── Navigation Types ───────────────────────────────────────────────────────────

export type RootStackParamList = {
  Welcome: undefined;
  Login: undefined;
  Register: undefined;
  Main: undefined;
};

export type MainTabParamList = {
  Home: undefined;
  Stamps: undefined;
  Profile: undefined;
};

export type HomeStackParamList = {
  MeetingList: undefined;
  MeetingDetail: { meeting: Meeting };
  CheckIn: { checkInData: CheckInResponse; meetingId: string };
};

export type StampsStackParamList = {
  StampList: undefined;
  StampDetail: { stamp: LocalStamp };
};

// ─── API Error ─────────────────────────────────────────────────────────────────

export interface ApiError {
  detail: string | { msg: string; type: string }[];
}
