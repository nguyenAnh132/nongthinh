import { CommonModule, isPlatformBrowser } from '@angular/common';
import { Component, DestroyRef, PLATFORM_ID, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { timeout } from 'rxjs';

export type TelemetryStatus = 'available' | 'disabled' | 'unavailable' | 'no-data';
export interface TelemetrySnapshot {
  checkedAt: string;
  metricsStatus: TelemetryStatus;
  tracesStatus: TelemetryStatus;
  services: { service: string; requestsPerSecond: number | null; errorsPerSecond: number | null;
    meanDurationMs: number | null; scrapeUp: number | null }[];
  traces: { traceId: string; service: string; startedAt: string; durationMs: number }[];
}
@Component({
  selector: 'app-observability', standalone: true, imports: [CommonModule],
  templateUrl: './observability.html', styleUrl: './observability.scss',
})
export class Observability {
  private readonly http = inject(HttpClient);
  private readonly destroyRef = inject(DestroyRef);
  readonly snapshot = signal<TelemetrySnapshot | null>(null);
  readonly loading = signal(false);
  readonly error = signal('');
  constructor() { if (isPlatformBrowser(inject(PLATFORM_ID))) this.refresh(); }
  refresh(): void {
    if (this.loading()) return;
    this.loading.set(true);
    this.error.set('');
    this.http.get<TelemetrySnapshot>('/api/v1/bo-portal/observability/summary')
      .pipe(timeout(20000), takeUntilDestroyed(this.destroyRef)).subscribe({
        next: (data) => { this.snapshot.set(data); this.loading.set(false); },
        error: (err) => {
          this.loading.set(false);
          if (err.status === 401 || err.status === 403) this.snapshot.set(null);
          this.error.set(err.status === 403 ? 'Bạn không có quyền xem dữ liệu vận hành.' :
            err.status === 401 ? 'Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.' :
            'Không thể tải dữ liệu mới. Nếu có dữ liệu cũ bên dưới, đó không phải trạng thái hiện tại.');
        },
      });
  }
  statusText(status: TelemetryStatus): string {
    return ({ available: 'Đã nhận dữ liệu', disabled: 'Chưa bật thu thập', unavailable: 'Không kết nối được nguồn',
      'no-data': 'Chưa có mẫu trong cửa sổ đo' })[status];
  }
}
