import apiClient from './client';
import {
  GenerateStampResponse,
  ValidateStampResponse,
  CheckOutResponse,
  Stamp,
} from '../types';

export interface GenerateStampParams {
  meeting_instance_id: string;
  latitude: number;
  longitude: number;
  device_id?: string;
}

export interface ValidateStampParams {
  stamp_token: string;
  latitude?: number;
  longitude?: number;
}

export interface CheckOutParams {
  meeting_instance_id: string;
  latitude: number;
  longitude: number;
}

export const stampsApi = {
  generate: async (params: GenerateStampParams): Promise<GenerateStampResponse> => {
    const response = await apiClient.post<GenerateStampResponse>('/stamps/generate', params);
    return response.data;
  },

  validate: async (params: ValidateStampParams): Promise<ValidateStampResponse> => {
    const response = await apiClient.post<ValidateStampResponse>('/stamps/validate', params);
    return response.data;
  },

  checkOut: async (params: CheckOutParams): Promise<CheckOutResponse> => {
    const response = await apiClient.post<CheckOutResponse>('/stamps/check-out', params);
    return response.data;
  },

  getStamp: async (id: string): Promise<Stamp> => {
    const response = await apiClient.get<Stamp>(`/stamps/${id}`);
    return response.data;
  },
};
