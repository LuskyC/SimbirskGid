// Подписи для интерфейса админки

export const KIND_LABEL: Record<string, string> = { place: 'Место', hotel: 'Жильё', restaurant: 'Кафе' }
export const ZONE_LABEL: Record<string, string> = {
  center: 'Центр', zasviyazhye: 'Засвияжье', zavolzhye: 'Заволжье',
}
export const CATEGORY_LABEL: Record<string, string> = {
  museum: 'Музей', architecture: 'Архитектура', nature: 'Природа и панорамы', aviation: 'Авиация', monument: 'Памятник',
  excursion: 'Экскурсия с гидом', theatre: 'Театр, вечернее событие',
  hostel: 'Хостел', apartments: 'Апартаменты', hotel_3: 'Отель 3*', hotel_4: 'Отель 4*',
}
export const INTEREST_LABEL: Record<string, string> = {
  history: 'История', architecture: 'Архитектура', volga_nature: 'Волга и природа', aviation: 'Авиация',
  food: 'Гастрономия', kids: 'С детьми',
}
export const MEAL_LABEL: Record<string, string> = { breakfast: 'Завтрак', lunch: 'Обед', dinner: 'Ужин' }
export const TIER_LABEL: Record<number, string> = { 1: 'Столовая, кофейня', 2: 'Кафе', 3: 'Ресторан' }
export const WEEKDAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']

export const ACTION_LABEL: Record<string, string> = {
  create: 'Создание', update: 'Правка', archive: 'В архив', restore: 'Из архива', import: 'Импорт',
  login: 'Вход', logout: 'Выход', lockout: 'Блокировка входа', password_change: 'Смена пароля',
  user_create: 'Новый сотрудник', user_update: 'Изменение сотрудника', user_reset_2fa: 'Сброс 2FA',
  user_unlock: 'Разблокировка',
  photo_upload: 'Загрузка фото',
    login_failed: 'Неудачная попытка входа', password_reset: 'Сброс пароля',
}

export const FIELD_LABEL: Record<string, string> = {
  id: 'Идентификатор', title: 'Название', zone: 'Район', address: 'Адрес', lat: 'Широта', lon: 'Долгота',
  hours: 'Часы работы', accessible: 'Доступность', description: 'Описание', tip: 'Совет', photos: 'Фото', links: 'Ссылки',
  reviews: 'Отзывы', rating: 'Рейтинг', demo: 'Заглушка', needs_check: 'Требует проверки', sources: 'Источники',
  category: 'Категория', interests: 'Интересы', price: 'Цена билета', duration_min: 'Длительность',
  price_per_night: 'Цена за ночь', room_capacity: 'Мест в номере', breakfast_included: 'Завтрак включён',
  affiliate_url: 'Ссылка на бронирование', cuisine: 'Кухня', tier: 'Уровень', avg_bill: 'Средний чек',
  meal_types: 'Приёмы пищи', vegetarian: 'Вегетарианское меню', adult_rub: 'взрослый, ₽', reduced_rub: 'льготный, ₽',
  checked_at: 'дата проверки', source_url: 'источник', verified: 'проверено', open: 'открытие', close: 'закрытие',
  price_per: 'Цена за', group_max: 'Человек в группе', slot: 'Время суток', months: 'Сезон (месяцы)',
}

export const fieldPath = (loc: string[]) =>
  loc.map((p) => (/^\d+$/.test(p) ? `№${Number(p) + 1}` : FIELD_LABEL[p] ?? p)).join(' → ')

export const fmtDateTime = (iso: string) =>
  new Date(iso).toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
