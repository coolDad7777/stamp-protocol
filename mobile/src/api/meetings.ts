import apiClient from './client';
import { Meeting, MeetingInstance, NearbyMeeting, CheckInResponse } from '../types';

export interface NearbyParams {
  latitude: number;
  longitude: number;
  radius_km?: number;
}

export const meetingsApi = {
  listMeetings: async (): Promise<Meeting[]> => {
    const response = await apiClient.get<Meeting[]>('/meetings/');
    return response.data;
  },

  getNearby: async (params: NearbyParams): Promise<NearbyMeeting[]> => {
    const response = await apiClient.get<NearbyMeeting[]>('/meetings/nearby', {
      params: {
        latitude: params.latitude,
        longitude: params.longitude,
        radius_km: params.radius_km ?? 10,
      },
    });
    return response.data;
  },

  getMeeting: async (id: string): Promise<Meeting> => {
    const response = await apiClient.get<Meeting>(`/meetings/${id}`);
    return response.data;
  },

  getMeetingInstances: async (id: string): Promise<MeetingInstance[]> => {
    const response = await apiClient.get<MeetingInstance[]>(`/meetings/${id}/instances`);
    return response.data;
  },

  checkIn: async (
    meetingId: string,
    latitude: number,
    longitude: number
  ): Promise<CheckInResponse> => {
    const response = await apiClient.post<CheckInResponse>(
      `/meetings/${meetingId}/check-in`,
      null,
      {
        params: { latitude, longitude },
      }
    );
    return response.data;
  },
};
