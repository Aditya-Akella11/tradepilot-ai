import { Routes } from '@angular/router';
import { authGuard, guestGuard, simulatorGuard } from './core/guards/auth.guard';
import { AdminPageComponent } from './features/admin/admin-page.component';
import { StockAnalysisPageComponent } from './features/analysis/stock-analysis-page.component';
import { AssistantPageComponent } from './features/assistant/assistant-page.component';
import { AuthPageComponent } from './features/auth/auth-page.component';
import { DashboardPageComponent } from './features/dashboard/dashboard-page.component';
import { NewsPageComponent } from './features/news/news-page.component';
import { PortfolioPageComponent } from './features/portfolio/portfolio-page.component';
import { ScreenerPageComponent } from './features/screener/screener-page.component';
import { FundamentalsPageComponent } from './features/fundamentals/fundamentals-page.component';
import { FundamentalsDetailPageComponent } from './features/fundamentals/fundamentals-detail-page.component';
import { SimulatorPageComponent } from './features/simulator/simulator-page.component';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  { path: 'login', component: AuthPageComponent, canActivate: [guestGuard] },
  { path: 'dashboard', component: DashboardPageComponent, canActivate: [authGuard] },
  { path: 'analysis', component: StockAnalysisPageComponent, canActivate: [authGuard] },
  { path: 'analysis/:ticker', component: StockAnalysisPageComponent, canActivate: [authGuard] },
  { path: 'screener', component: ScreenerPageComponent, canActivate: [authGuard] },
  { path: 'fundamentals', component: FundamentalsPageComponent, canActivate: [authGuard] },
  { path: 'fundamentals/:ticker', component: FundamentalsDetailPageComponent, canActivate: [authGuard] },
  { path: 'assistant', component: AssistantPageComponent, canActivate: [authGuard] },
  { path: 'portfolio', component: PortfolioPageComponent, canActivate: [authGuard] },
  { path: 'news', component: NewsPageComponent, canActivate: [authGuard] },
  { path: 'admin', component: AdminPageComponent, canActivate: [authGuard] },
  { path: 'simulator', component: SimulatorPageComponent, canActivate: [simulatorGuard] },
  { path: '**', redirectTo: 'dashboard' },
];
