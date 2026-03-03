import apiClient from './client';
import { LoginResponse, RegisterResponse, RefreshResponse, User } from '../types';

export interface LoginParams {
  email: string;
  password: string;
}

export interface RegisterParams {
  username: string;
  email: string;
  password: string;
}

export const authApi = {
  login: async (params: LoginParams): Promise<LoginResponse> => {
    const response = await apiClient.post<LoginResponse>('/auth/login', params);
    return response.data;
  },

  register: async (params: RegisterParams): Promise<RegisterResponse> => {
    const response = await apiClient.post<RegisterResponse>('/auth/register', params);
    return response.data;
  },

  refresh: async (refreshToken: string): Promise<RefreshResponse> => {
    const response = await apiClient.post<RefreshResponse>('/auth/refresh', {
      refresh_token: refreshToken,
    });
    return response.data;
  },

  getMe: async (): Promise<User> => {
    const response = await apiClient.get<User>('/auth/me');
    return response.data;
  },
};
