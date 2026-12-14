import { Routes } from '@angular/router';
import { Home } from './home/home';

export const routes: Routes = [
  { path: '', component: Home, pathMatch: 'full' },
  {
    path: 'food',
    title: 'Food | David Simões',
    loadComponent: () => import('./food/food').then((m) => m.Food),
  },
  { path: '**', redirectTo: '' },
];
