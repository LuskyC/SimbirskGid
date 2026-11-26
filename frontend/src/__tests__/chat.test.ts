import { describe, expect, it } from 'vitest'
import { buildContext, MAX_TEXT, type Turn } from '../chat'

describe('buildContext', () => {
  it('первый запрос отправляется как есть', () => {
    expect(buildContext([{ role: 'user', text: 'Мы вдвоём на выходные' }])).toBe('Мы вдвоём на выходные')
  })

  it('ответ идёт вместе с вопросом помощника', () => {
    const turns: Turn[] = [
      { role: 'user', text: 'Мы вдвоём на выходные' },
      { role: 'assistant', text: 'Понял: 2 дня. Какой у вас бюджет?', question: 'Какой у вас бюджет?' },
      { role: 'user', text: '20 тысяч' },
    ]
    expect(buildContext(turns)).toBe('Мы вдвоём на выходные Вопрос помощника: «Какой у вас бюджет?» Ответ: 20 тысяч')
  })

  it('не превышает лимит сервера и сохраняет последний ответ', () => {
    const turns: Turn[] = [
      { role: 'user', text: 'а'.repeat(1000) },
      { role: 'assistant', text: 'В'.repeat(200), question: 'В'.repeat(200) },
      { role: 'user', text: 'ответ один' },
      { role: 'assistant', text: 'Понял.' },
      { role: 'user', text: 'ответ два' },
    ]
    const c = buildContext(turns)
    expect(c.length).toBeLessThanOrEqual(MAX_TEXT)
    expect(c.endsWith('Ответ: ответ два')).toBe(true)
  })
})
