import { notifications as mockNotifications } from "@/data/mock";
import { isMock, mockResponse, request } from "./client";

export interface AppNotification {
  id: string;
  title: string;
  body: string;
  createdAt: string;
  read: boolean;
}

let mockRows: AppNotification[] | undefined;

export async function listNotifications(): Promise<AppNotification[]> {
  if (isMock()) {
    mockRows ??= mockNotifications.map((item) => ({
      id: item.id,
      title: item.title,
      body: item.detail,
      createdAt: item.time,
      read: false,
    }));
    return mockResponse(mockRows.map((item) => ({ ...item })));
  }

  return request<AppNotification[]>("/notifications");
}

export async function markNotificationRead(id: string, read = true): Promise<AppNotification> {
  if (isMock()) {
    const item = mockRows?.find((notification) => notification.id === id);
    if (!item) throw new Error("Notification not found");
    item.read = read;
    return mockResponse({ ...item });
  }

  return request<AppNotification>(`/notifications/${id}`, {
    method: "PUT",
    json: { read },
  });
}
