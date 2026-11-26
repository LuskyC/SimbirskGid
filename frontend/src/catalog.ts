import { useQuery } from '@tanstack/react-query'
import { api, type CatalogSummary, type Photo } from './api'

const EMPTY: CatalogSummary = { places: [], entities: {} }

/** Витрина каталога и фото записей: один запрос на всю страницу, кеш на 5 минут. */
export function useCatalog() {
  const q = useQuery({ queryKey: ['catalog-summary'], queryFn: api.catalog, staleTime: 5 * 60_000 })
  return { ...q, data: q.data ?? EMPTY }
}

export function photoOf(cat: CatalogSummary, id: string | null | undefined): Photo | null {
  return id ? cat.entities[id]?.photo ?? null : null
}

/** Подпись автора для свободных лицензий (CC BY, CC BY-SA требуют указывать автора и лицензию). */
export const credit = (p: Photo) => `Фото: ${p.author}, ${p.license}`
