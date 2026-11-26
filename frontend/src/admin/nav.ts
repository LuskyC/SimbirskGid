/** Переход по разделам админки (маршрут в hash). */
export const go = (r: string) => { window.location.hash = `#/${r}` }
