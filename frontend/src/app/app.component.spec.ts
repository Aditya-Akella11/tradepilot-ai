import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { AppComponent } from './app.component';

describe('AppComponent', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AppComponent],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
  });

  it('should create the app shell', () => {
    const fixture = TestBed.createComponent(AppComponent);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('shows a blocking spinner while the session is being initialized', () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();

    const loadingStatus = fixture.nativeElement.querySelector('[role="status"]');
    expect(loadingStatus).not.toBeNull();
    expect(loadingStatus.textContent).toContain('Loading your session...');
  });
});
