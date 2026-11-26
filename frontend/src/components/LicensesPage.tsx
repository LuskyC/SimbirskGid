import type { ReactNode } from 'react'
import type { Photo } from '../api'
import { EXTERNAL } from '../booking'
import { useCatalog } from '../catalog'

/** «CC BY-SA 4.0» -> страница лицензии на сайте Creative Commons (русская версия). */
export function licenseUrl(license: string): string | null {
  const m = /^CC (BY(?:-SA|-NC|-ND|-NC-SA|-NC-ND)?) (\d\.\d)$/i.exec(license.trim())
  if (m) return `https://creativecommons.org/licenses/${m[1].toLowerCase()}/${m[2]}/deed.ru`
  if (/^CC0/i.test(license)) return 'https://creativecommons.org/publicdomain/zero/1.0/deed.ru'
  return null
}

// Фото, которые лежат в оформлении сайта, а не в каталоге
const SITE_PHOTOS: (Photo & { where: string })[] = [
  { where: 'Первый экран (Волга)', url: '/photos/hero-volga.jpg', author: 'Vyacheslav Bukharov', license: 'CC BY-SA 4.0',
    source: 'https://commons.wikimedia.org/wiki/File:Volga_in_Ulyanovsk.jpg' },
  { where: 'Идея «История и Волга»', url: '/photos/idea-history.jpg', author: 'kikiwis', license: 'CC BY 3.0',
    source: 'https://commons.wikimedia.org/wiki/File:The_state_historical_memorial_complex_%22Lenin%60s_Hometown%22._Ulyanovsk._Russia._%D0%9C%D1%83%D0%B7%D0%B5%D0%B9_%22%D0%A0%D0%BE%D0%B4%D0%B8%D0%BD%D0%B0_%D0%9B%D0%B5%D0%BD%D0%B8%D0%BD%D0%B0%22._%D0%A3%D0%BB%D1%8C%D1%8F%D0%BD%D0%BE%D0%B2%D1%81%D0%BA._%D0%A0%D0%BE%D1%81%D1%81%D0%B8%D1%8F_-_panoramio_(2).jpg' },
  { where: 'Идея «Город и самолёты»', url: '/photos/idea-city.jpg', author: 'Berserkerus', license: 'CC BY-SA 2.5',
    source: 'https://commons.wikimedia.org/wiki/File:The_city_of_Ulyanovsk,_Russia,_Jan._2007.jpg' },
  { where: 'Идея «Спокойно, с ребёнком»', url: '/photos/idea-family.jpg', author: 'Vadimgimov', license: 'CC BY-SA 4.0',
    source: 'https://commons.wikimedia.org/wiki/File:Ulyanovsk_Goncharova_35.jpg' },
]

const LIBRARIES: [string, string][] = [
  ['React, React DOM', 'MIT'], ['TanStack Query', 'MIT'], ['Zustand', 'MIT'], ['Lucide (иконки)', 'ISC'],
  ['Tailwind CSS', 'MIT'], ['Vite', 'MIT'], ['FastAPI', 'MIT'], ['Uvicorn', 'BSD-3-Clause'], ['Pydantic', 'MIT'],
  ['SQLAlchemy, Alembic', 'MIT'], ['SlowAPI', 'MIT'], ['HTTPX', 'BSD-3-Clause'], ['argon2-cffi', 'MIT'],
  ['cryptography', 'Apache-2.0 или BSD-3-Clause'], ['Segno (QR-коды)', 'BSD-3-Clause'], ['Pillow', 'MIT-CMU'],
  ['psycopg', 'LGPL-3.0 (используется как отдельная библиотека без изменений)'],
]

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="space-y-2 leading-relaxed text-ink/90">{children}</div>
    </section>
  )
}

function Credit({ name, p }: { name: string; p: Photo }) {
  const lic = licenseUrl(p.license)
  return (
    <li className="flex gap-3">
      <img src={p.url} alt="" loading="lazy" className="size-12 shrink-0 rounded-lg object-cover" />
      <span className="min-w-0 text-sm">
        <span className="block font-semibold text-ink">{name}</span>
        <span className="text-muted">
          Автор: {p.author} ·{' '}
          {lic ? <a href={lic} {...EXTERNAL} className="underline hover:text-volga">{p.license}</a> : p.license}
          {p.source && <> · <a href={p.source} {...EXTERNAL} className="underline hover:text-volga">оригинал</a></>}
        </span>
      </span>
    </li>
  )
}

export function LicensesPage() {
  const { data: cat } = useCatalog()
  const photos = Object.entries(cat.entities)
    .filter(([, e]) => e.photo)
    .sort(([, a], [, b]) => a.title.localeCompare(b.title, 'ru'))
  return (
    <>
      <h1 className="text-2xl font-bold">Лицензии и источники</h1>

      <Section title="Тексты о местах">
        <p>
          Описания мест, советы и маршруты написаны для «Симбирск Гида» заново. Факты (даты, часы работы, цены)
          сверены с открытыми публикациями: «Российская газета», Тонкости туризма, Командировка, Спутник8, 101Hotels
          и Яндекс Афиша. Ссылка на источник хранится в каждой записи каталога. Тексты этих сайтов мы не копируем:
          перед публикацией описания сравниваются с источниками на совпадение фраз.
        </p>
      </Section>

      <Section title="Фотографии">
        <p>
          Все фото взяты с Wikimedia Commons по свободным лицензиям Creative Commons. Мы уменьшили и обрезали
          их под размер карточек, других изменений нет. Фото по лицензии CC BY-SA можно использовать дальше на
          тех же условиях.
        </p>
        <ul className="grid gap-3 sm:grid-cols-2">
          {SITE_PHOTOS.map((p) => <Credit key={p.url} name={p.where} p={p} />)}
          {photos.map(([id, e]) => <Credit key={id} name={e.title} p={e.photo!} />)}
        </ul>
      </Section>

      <Section title="Карта">
        <p>
          Карта и поиск организаций — сервисы Яндекса (API Яндекс Карт), используются по условиям Яндекса.
          Права на картографические данные принадлежат ООО «Яндекс» и его партнёрам.
        </p>
      </Section>

      <Section title="Шрифт">
        <p>
          Golos Text, © The Golos Text Project Authors, лицензия{' '}
          <a href="/fonts/OFL.txt" className="underline hover:text-volga">SIL Open Font License 1.1</a>.
        </p>
      </Section>

      <Section title="Открытые библиотеки">
        <ul className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
          {LIBRARIES.map(([n, l]) => (
            <li key={n} className="flex justify-between gap-3 border-b border-line py-1">
              <span>{n}</span><span className="text-right text-muted">{l}</span>
            </li>
          ))}
        </ul>
        <p className="text-sm text-muted">Полный список с версиями — в файле THIRD_PARTY_LICENSES.md в исходном коде проекта.</p>
      </Section>

      <Section title="Название">
        <p>
          «Симбирск Гид» — название проекта. Названия гостиниц, кафе, музеев и сервисов бронирования
          принадлежат их владельцам и указаны только чтобы показать, куда идти и где бронировать.
        </p>
      </Section>
    </>
  )
}
