<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useIntersectionObserver } from '@vueuse/core'
import type { Category, NewsItem } from './api/types'
import { fetchItemsPage, fetchMeta } from './api/client'
import { formatYmdHms } from './utils/formatTime'

const CATS: { id: Category; label: string }[] = [
  { id: 'research', label: '研究前沿' },
  { id: 'industry', label: '产业前沿' },
  { id: 'japan', label: '日本前沿' },
]

const category = ref<Category>('research')
const items = ref<NewsItem[]>([])
const nextPage = ref(1)
const hasMore = ref(true)
const loading = ref(false)
const loadingMore = ref(false)
const errorMsg = ref<string | null>(null)
const expanded = ref<Set<string>>(new Set())
const lastUpdated = ref<string>('—')
const serverVersion = ref<number | null>(null)
const itemCount = ref<number | null>(null)

const sentinel = ref<HTMLElement | null>(null)

function toggleExpand(id: string) {
  const s = new Set(expanded.value)
  if (s.has(id)) s.delete(id)
  else s.add(id)
  expanded.value = s
}

const isExpanded = (id: string) => expanded.value.has(id)

async function loadPage(reset: boolean) {
  if (!reset) {
    if (!hasMore.value) return
    if (loading.value || loadingMore.value) return
  }
  if (reset) {
    items.value = []
    nextPage.value = 1
    hasMore.value = true
    errorMsg.value = null
  }
  if (!hasMore.value && !reset) return
  const page = nextPage.value
  const isFirst = page === 1
  if (isFirst) loading.value = true
  else loadingMore.value = true
  try {
    const data = await fetchItemsPage(category.value, page, 10)
    if (reset || page === 1) {
      items.value = data.items
    } else {
      items.value = [...items.value, ...data.items]
    }
    hasMore.value = data.has_more
    if (data.has_more) nextPage.value = page + 1
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
    loadingMore.value = false
  }
}

function onTab(c: Category) {
  if (c === category.value) return
  category.value = c
}

watch(category, () => {
  loadPage(true)
})

async function refreshMeta() {
  try {
    const m = await fetchMeta()
    lastUpdated.value = m.last_updated != null ? formatYmdHms(m.last_updated) : '—'
    serverVersion.value = m.version
    itemCount.value = m.item_count ?? null
  } catch {
    /* ignore */
  }
}

/** 定时轮询 meta：后端每小时整点 bump version；若变化则静默重载当前分类列表 */
let pollTimer: ReturnType<typeof setInterval> | null = null

function startTimers() {
  pollTimer = setInterval(async () => {
    try {
      const m = await fetchMeta()
      if (serverVersion.value != null && m.version !== serverVersion.value) {
        serverVersion.value = m.version
        lastUpdated.value = m.last_updated != null ? formatYmdHms(m.last_updated) : '—'
        itemCount.value = m.item_count ?? null
        await loadPage(true)
      } else {
        lastUpdated.value = m.last_updated != null ? formatYmdHms(m.last_updated) : '—'
        serverVersion.value = m.version
        itemCount.value = m.item_count ?? null
      }
    } catch {
      /* ignore */
    }
  }, 60_000)
}

onMounted(async () => {
  await refreshMeta()
  await loadPage(true)
  startTimers()
})

useIntersectionObserver(
  sentinel,
  ([entry]) => {
    if (!entry?.isIntersecting) return
    if (loading.value || loadingMore.value) return
    if (!hasMore.value) return
    loadPage(false)
  },
  { rootMargin: '120px' },
)

const showBottomLoader = computed(() => loadingMore.value && items.value.length > 0)
const showEnd = computed(() => !hasMore.value && items.value.length > 0 && !loading.value)
</script>

<template>
  <div class="app-shell">
    <header class="top-bar">
      <div class="brand">
        <div class="brand-title">AINews</div>
        <div class="brand-sub">AI · frontier feed</div>
      </div>
      <div class="meta-pill" :title="`共 ${itemCount ?? '…'} 条 · 更新 ${lastUpdated}`">
        {{ itemCount != null ? `${itemCount} 条` : '…' }} · 更新 {{ lastUpdated }}
      </div>
    </header>

    <nav class="tabs" aria-label="分类">
      <button
        v-for="t in CATS"
        :key="t.id"
        type="button"
        class="tab"
        :aria-selected="category === t.id"
        @click="onTab(t.id)"
      >
        {{ t.label }}
      </button>
    </nav>

    <div v-if="errorMsg" class="error" role="alert">{{ errorMsg }}</div>

    <section class="list" aria-live="polite">
      <article v-for="it in items" :key="it.id" class="card">
        <div class="card-head">
          <h2 class="card-title">{{ it.title }}</h2>
          <button
            type="button"
            class="expand-btn"
            :aria-expanded="isExpanded(it.id)"
            aria-label="展开或收起摘要"
            @click="toggleExpand(it.id)"
          >
            <svg v-if="!isExpanded(it.id)" viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path stroke-width="2" stroke-linecap="round" d="M6 9l6 6 6-6" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path stroke-width="2" stroke-linecap="round" d="M6 15l6-6 6 6" />
            </svg>
          </button>
        </div>
        <p class="summary" :class="{ clamp: !isExpanded(it.id) }">{{ it.summary }}</p>
        <div class="meta-row">
          <span class="meta-left">{{ it.source_name }}</span>
          <span class="meta-time">{{ formatYmdHms(it.published_at) }}</span>
        </div>
        <div class="meta-row" style="margin-top: 6px">
          <a class="source-link" :href="it.source_url" target="_blank" rel="noopener noreferrer">一手出处</a>
        </div>
      </article>

      <div v-if="loading && items.length === 0" class="load-row">
        <span class="spinner" aria-hidden="true" />
        <span>加载中…</span>
      </div>

      <div ref="sentinel" class="sentinel" aria-hidden="true" />

      <div v-if="showBottomLoader" class="load-row">
        <span class="spinner" aria-hidden="true" />
        <span>加载下一页…</span>
      </div>
      <div v-if="showEnd" class="load-row">没有更多了</div>
    </section>
  </div>
</template>
