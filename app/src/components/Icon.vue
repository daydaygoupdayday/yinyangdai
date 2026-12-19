<script setup lang="ts">
// 内联 SVG 图标集（lucide 风格，18px 线框）
defineProps<{ name: string; size?: number }>();
</script>

<template>
  <svg
    :width="size ?? 18"
    :height="size ?? 18"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="2"
    stroke-linecap="round"
    stroke-linejoin="round"
  >
    <template v-if="name === 'eye'">
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z" />
      <circle cx="12" cy="12" r="3" />
    </template>
    <template v-else-if="name === 'home'">
      <path d="M4 21V8l8-5 8 5v13" /><path d="M9 21v-6h6v6" />
    </template>
    <template v-else-if="name === 'database'">
      <ellipse cx="12" cy="5" rx="8" ry="3" />
      <path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5" />
      <path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" />
    </template>
    <template v-else-if="name === 'archive'">
      <rect x="3" y="4" width="18" height="4" rx="1" />
      <path d="M5 8v12h14V8" /><path d="M10 12h4" />
    </template>
    <template v-else-if="name === 'user-search'">
      <circle cx="10" cy="8" r="4" /><path d="M3 21c0-4 3-6 7-6" />
      <circle cx="17.5" cy="16.5" r="3.5" /><path d="m21 20-1.5-1.5" />
    </template>
    <template v-else-if="name === 'clipboard'">
      <rect x="5" y="4" width="14" height="17" rx="2" />
      <path d="M9 4a3 3 0 0 1 6 0" /><path d="m9 13 2 2 4-4" />
    </template>
    <template v-else-if="name === 'mask'">
      <path d="M4 5c0 8 3.5 14 8 14s8-6 8-14" />
      <path d="M4 5c5 2 11 2 16 0" />
      <path d="M9 11c.6.6 1.6.6 2 0M13 11c.6.6 1.6.6 2 0" />
      <path d="M3 3l2 2M21 3l-2 2" />
    </template>
    <template v-else-if="name === 'gauge'">
      <path d="M12 15l4-6" /><circle cx="12" cy="15" r="1.5" fill="currentColor" />
      <path d="M4.5 18a9 9 0 1 1 15 0" />
    </template>
    <template v-else-if="name === 'dice'">
      <rect x="4" y="4" width="16" height="16" rx="3" />
      <circle cx="9" cy="9" r="1.2" fill="currentColor" />
      <circle cx="15" cy="15" r="1.2" fill="currentColor" />
      <circle cx="15" cy="9" r="1.2" fill="currentColor" />
      <circle cx="9" cy="15" r="1.2" fill="currentColor" />
    </template>
    <template v-else-if="name === 'puzzle'">
      <path d="M10 4h4a1 1 0 0 1 1 1v2a2 2 0 1 0 4 0V4h2v6h-2a2 2 0 1 0 0 4h2v6h-6v-2a2 2 0 1 0-4 0v2H4v-6h2a2 2 0 1 0 0-4H4V4h6" />
    </template>
    <template v-else-if="name === 'gem'">
      <path d="M7 3h10l4 6-9 12L3 9Z" /><path d="M3 9h18M9 3 7 9l5 12 5-12-2-6" />
    </template>
    <template v-else-if="name === 'bag'">
      <path d="M6 8h12l1 13H5L6 8Z" /><path d="M9 8a3 3 0 0 1 6 0" />
    </template>
    <template v-else-if="name === 'building'">
      <rect x="5" y="3" width="14" height="18" rx="1" />
      <path d="M9 7h2M13 7h2M9 11h2M13 11h2M9 15h2M13 15h2M11 21v-3h2v3" />
    </template>
    <template v-else-if="name === 'wrench'">
      <path d="M14.7 6.3a4.5 4.5 0 0 0-6 6L3 18l3 3 5.7-5.7a4.5 4.5 0 0 0 6-6L14 13l-3-3 3.7-3.7Z" />
    </template>
    <template v-else-if="name === 'windows'">
      <rect x="3" y="5" width="13" height="10" rx="1.5" />
      <path d="M8 19h10a2 2 0 0 0 2-2V9" />
    </template>
    <template v-else-if="name === 'map-pin'">
      <path d="M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11Z" />
      <circle cx="12" cy="10" r="2.5" />
    </template>
    <template v-else-if="name === 'book-open'">
      <path d="M12 6c-2-1.5-5-2-8-2v14c3 0 6 .5 8 2 2-1.5 5-2 8-2V4c-3 0-6 .5-8 2Z" />
      <path d="M12 6v14" />
    </template>
    <template v-else-if="name === 'brush'">
      <path d="M4 20c1 1 3 1 4 0 1.5-1.5 1-3 2-4l9-11-4-4L4 12c-1 1-.5 2.5-2 4-1 1-1 3 2 4Z" />
    </template>
    <template v-else-if="name === 'users'">
      <circle cx="9" cy="8" r="3.5" /><path d="M3 20c0-3.5 2.5-5.5 6-5.5s6 2 6 5.5" />
      <circle cx="17.5" cy="9" r="2.5" /><path d="M16 14.7c3 .2 5 2.2 5 5.3" />
    </template>
    <template v-else-if="name === 'calendar'">
      <rect x="3" y="5" width="18" height="16" rx="2" />
      <path d="M3 10h18M8 3v4M16 3v4" />
    </template>
    <template v-else-if="name === 'help'">
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9a2.5 2.5 0 0 1 5 0c0 1.7-2.5 2-2.5 3.5" />
      <circle cx="12" cy="17" r="0.5" fill="currentColor" />
    </template>
    <template v-else-if="name === 'crown'">
      <path d="M4 18h16M4 18 3 7l5 4 4-6 4 6 5-4-1 11" />
    </template>
    <template v-else-if="name === 'settings'">
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" />
    </template>
    <template v-else-if="name === 'refresh'">
      <path d="M21 12a9 9 0 1 1-3-6.7" /><path d="M21 3v6h-6" />
    </template>
    <template v-else-if="name === 'upload'">
      <path d="M12 16V4" /><path d="m6 10 6-6 6 6" /><path d="M4 20h16" />
    </template>
    <template v-else-if="name === 'broom'">
      <path d="m14 6 4 4M8 20l-4-4 8-12 4 2 2 4-10 10Z" /><path d="m6 16 4 4" />
    </template>
    <template v-else-if="name === 'zap'">
      <path d="M13 2 4 14h6l-1 8 9-12h-6l1-8Z" />
    </template>
    <template v-else-if="name === 'chart'">
      <path d="M4 20V10M10 20V4M16 20v-8M22 20H2" />
    </template>
    <template v-else-if="name === 'swords'">
      <path d="M3 3l6 6M3 3v4M3 3h4M14 14l7 7M21 21v-4M21 21h-4" />
      <path d="M21 3 15 9M21 3v4M21 3h-4M3 21l6-6M3 21v-4M3 21h4" />
    </template>
    <template v-else-if="name === 'sort'">
      <path d="M7 4v16M7 20l-3-3M7 20l3-3M17 20V4M17 4l-3 3M17 4l3 3" />
    </template>
    <template v-else-if="name === 'chat'">
      <path d="M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5Z" />
    </template>
    <template v-else-if="name === 'phone'">
      <rect x="7" y="2" width="10" height="20" rx="2" /><path d="M11 18h2" />
    </template>
    <template v-else-if="name === 'card'">
      <rect x="2" y="5" width="20" height="14" rx="2" /><path d="M2 10h20" />
    </template>
    <template v-else-if="name === 'heart'">
      <path d="M12 21S4 13.9 4 8.9A4.4 4.4 0 0 1 12 6a4.4 4.4 0 0 1 8 2.9c0 5-8 12.1-8 12.1Z" />
    </template>
    <template v-else-if="name === 'ticket'">
      <path d="M3 8a2 2 0 0 0 2-2h14a2 2 0 0 0 2 2v3a2 2 0 0 0 0 4v3a2 2 0 0 0-2 2H5a2 2 0 0 0-2-2v-3a2 2 0 0 0 0-4V8Z" />
      <path d="M13 6v2M13 11v2M13 16v2" />
    </template>
    <template v-else-if="name === 'play'">
      <circle cx="12" cy="12" r="9" /><path d="m10 8 6 4-6 4V8Z" fill="currentColor" />
    </template>
    <template v-else>
      <circle cx="12" cy="12" r="9" />
    </template>
  </svg>
</template>
