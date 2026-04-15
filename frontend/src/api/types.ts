export type Category = 'research' | 'industry' | 'japan'

export interface NewsItem {
  id: string
  title: string
  summary: string
  source_name: string
  source_url: string
  published_at?: string
  category: Category
}

export interface ItemsPage {
  items: NewsItem[]
  total: number
  page: number
  page_size: number
  has_more: boolean
}

export interface MetaResponse {
  last_updated: string | null
  version: number
  item_count?: number
}
