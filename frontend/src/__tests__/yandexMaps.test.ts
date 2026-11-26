import { describe, expect, it } from 'vitest'
import { fitLocation } from '../yandexMaps'

describe('fitLocation', () => {
  it('одна точка: крупный масштаб', () => {
    expect(fitLocation([[48.4, 54.31]], 600, 400)).toEqual({ center: [48.4, 54.31], zoom: 15 })
  })
  it('центр между точками, масштаб тем меньше, чем шире разброс', () => {
    const near = fitLocation([[48.40, 54.31], [48.41, 54.32]], 600, 400)
    const far = fitLocation([[48.28, 54.27], [48.59, 54.36]], 600, 400)
    expect(near.center[0]).toBeCloseTo(48.405, 3)
    expect(far.zoom).toBeLessThan(near.zoom)
    expect(far.zoom).toBeGreaterThanOrEqual(9)
  })
})
