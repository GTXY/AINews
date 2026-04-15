import axios from 'axios'
import type { Category, ItemsPage, MetaResponse } from './types'

const http = axios.create({
  baseURL: '',
  timeout: 15000,
})

export async function fetchItemsPage(category: Category, page: number, pageSize = 10): Promise<ItemsPage> {
  const { data } = await http.get<ItemsPage>('/api/items', {
    params: { category, page, page_size: pageSize },
  })
  return data
}

export async function fetchMeta(): Promise<MetaResponse> {
  const { data } = await http.get<MetaResponse>('/api/meta')
  return data
}
