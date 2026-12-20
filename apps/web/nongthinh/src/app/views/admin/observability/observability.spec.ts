import { TestBed } from '@angular/core/testing';
import { HttpClient } from '@angular/common/http';
import { of, Subject, throwError } from 'rxjs';
import { Observability, TelemetrySnapshot } from './observability';
const snapshot: TelemetrySnapshot = { checkedAt: '2026-12-20T00:00:00Z', metricsStatus:'no-data', tracesStatus:'disabled',
  services:[{service:'post-service', requestsPerSecond:null, errorsPerSecond:null, meanDurationMs:null, scrapeUp:null}], traces:[] };
describe('Observability admin page', () => {
  let get: ReturnType<typeof vi.fn>;
  beforeEach(async () => {
    get=vi.fn(() => of(snapshot));
    await TestBed.configureTestingModule({imports:[Observability], providers:[{provide:HttpClient,useValue:{get}}]}).compileComponents();
  });
  it('loads protected endpoint and shows missing samples not fake zero', () => {
    const fixture=TestBed.createComponent(Observability); fixture.detectChanges();
    expect(get).toHaveBeenCalledWith('/api/v1/bo-portal/observability/summary');
    expect(fixture.nativeElement.textContent).toContain('Chưa có mẫu');
    expect(fixture.nativeElement.querySelector('tbody tr').textContent).toContain('—');
    expect(fixture.nativeElement.textContent).toContain('Chưa bật thu thập');
  });
  it('prevents concurrent refresh and renders safe authorization failure', () => {
    const pending=new Subject<TelemetrySnapshot>(); get.mockReturnValue(pending);
    const fixture=TestBed.createComponent(Observability); fixture.componentInstance.refresh();
    expect(get).toHaveBeenCalledTimes(1);
    pending.error({status:403, message:'backend token secret'}); fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('không có quyền');
    expect(fixture.nativeElement.textContent).not.toContain('secret');
  });
  it.each([401, 403])('clears previously visible telemetry after HTTP %s', (status) => {
    const fixture=TestBed.createComponent(Observability);
    expect(fixture.componentInstance.snapshot()).toEqual(snapshot);
    get.mockReturnValue(throwError(() => ({status})));
    fixture.componentInstance.refresh(); fixture.detectChanges();
    expect(fixture.componentInstance.snapshot()).toBeNull();
    expect(fixture.nativeElement.textContent).not.toContain('post-service');
  });
  it('retains old data with an explicit stale warning after failed refresh', () => {
    const fixture=TestBed.createComponent(Observability);
    get.mockReturnValue(throwError(() => ({status:503})));
    fixture.componentInstance.refresh(); fixture.detectChanges();
    expect(fixture.componentInstance.snapshot()).toEqual(snapshot);
    expect(fixture.nativeElement.textContent).toContain('không phải trạng thái hiện tại');
  });
});
