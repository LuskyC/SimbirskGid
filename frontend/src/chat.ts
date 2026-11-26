// Переписка с ИИ-помощником на главной странице

/** question: сам уточняющий вопрос (без пересказа понятых параметров), если помощник его задал */
export type Turn = { role: 'user' | 'assistant'; text: string; question?: string }

export const MAX_QUESTIONS = 2   // больше двух уточнений подряд помощник не задаёт
export const MAX_TURNS = 8
export const MAX_TEXT = 1000     // столько символов принимает сервер

/** Вся переписка одним текстом: сервер не хранит историю, поэтому каждый раз получает её целиком. */
export function buildContext(turns: Turn[]): string {
  const [first, ...rest] = turns
  if (!first) return ''
  const tail = rest.map((t) => (t.role === 'assistant'
    ? (t.question ? ` Вопрос помощника: «${t.question}»` : '')
    : ` Ответ: ${t.text}`)).join('')
  // Если переписка длинная, сохраняем начало запроса и самые свежие ответы
  const keep = tail.length > MAX_TEXT - 200 ? tail.slice(-(MAX_TEXT - 200)) : tail
  return first.text.slice(0, MAX_TEXT - keep.length) + keep
}
