<script setup lang="ts">
import { computed } from 'vue'
import type { Dish } from '../types/restaurant'
import { labels, tasteGroupNames } from '../types/restaurant'
import { money } from '../api/client'
const props=defineProps<{ dish: Dish; recommended?: boolean; position?:number; disabled?:boolean; actionLabel?:string; compactTastes?:boolean; tasteGroups?:Record<string,string> }>()
defineEmits<{ add:[]; evidence:[] }>()
const tasteTags=computed(()=>{
  const tags=new Map<string,string[]>()
  for(const taste of props.dish.tastes){
    const name=props.compactTastes ? props.tasteGroups?.[taste.name] || tasteGroupNames[taste.name] || taste.name : taste.name
    const descriptions=tags.get(name) || []
    tags.set(name,[...descriptions,taste.name])
  }
  return [...tags.entries()].slice(0,props.compactTastes ? 2 : undefined)
})
</script>

<template>
  <article class="dish-card">
    <div class="dish-media">
      <span v-if="position" class="dish-position" :aria-label="'第'+position+'道'">{{ position }}</span>
      <img v-if="dish.image_path" :src="dish.image_path" :alt="dish.name" loading="lazy">
      <div v-else class="drink-art" aria-hidden="true"><span></span></div>
      <strong class="dish-price">{{ money(dish.price_fen) }}<small>/{{ dish.serving_unit }}</small></strong>
    </div>
    <div class="dish-content">
      <div class="row between"><span class="meta">{{ dish.cuisine }} · {{ labels[dish.menu_category] }}</span>
        <span :class="['badge',dish.issue ? 'warn' : 'quiet']">{{ dish.issue ? labels[dish.issue] : '余 ' + dish.available_qty }}</span></div>
      <h3>{{ dish.name }}</h3>
      <div class="tags">
        <span v-for="[name,details] in tasteTags" :key="name" class="tag" :title="details.join('、')">{{ name }}</span>
        <span v-if="dish.allergens.length" class="tag alert">含 {{ dish.allergens.join(' / ') }}</span>
        <span v-if="dish.allergy_matches?.length" class="tag alert">本桌过敏 · {{ dish.allergy_matches.join(' / ') }}</span>
        <span v-else-if="dish.diet_matches?.length" class="tag alert">本桌忌口</span>
        <span v-if="dish.composition" class="tag composition" :title="dish.composition">{{ dish.composition }}</span>
      </div>
      <div class="row between card-actions">
        <button type="button" class="link" @click="$emit('evidence')">配料与来源</button>
        <button type="button" class="primary small" :disabled="disabled || Boolean(dish.issue)" @click="$emit('add')">{{ actionLabel || (recommended ? '选择这道' : '加菜') }}</button>
      </div>
    </div>
  </article>
</template>
