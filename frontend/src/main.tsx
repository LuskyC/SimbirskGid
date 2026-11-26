import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './index.css'

// Только отметка даты во вкладке. Сервер получает единицу без идентификатора.
async function countVisit() {
  try {
    const day = new Date(Date.now() + 4 * 3600_000).toISOString().slice(0, 10)
    if (sessionStorage.getItem('guide-visit-day') === day) return
    const response = await fetch('/api/v1/visit', {
      method: 'POST', headers: { 'X-Guide-Visit': '1' }, credentials: 'omit', keepalive: true,
    })
    if (response.ok) sessionStorage.setItem('guide-visit-day', day)
  } catch { /* Статистика необязательна для подбора поездки. */ }
}
void countVisit()

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 60_000, refetchOnWindowFocus: false } },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)
