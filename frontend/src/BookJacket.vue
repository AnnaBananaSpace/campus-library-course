<script setup>
import {computed} from 'vue'
const props=defineProps({book:Object})
const themes=[
 ['深度学习','#132f51','#6ee6d9'],['数据密集','#00625e','#c3f48d'],['乡土中国','#f6dfb0','#743b23'],['统计学习','#473673','#fed996'],['看不见的城市','#a23f30','#ffe1af'],['算法导论','#174463','#ffd26f']
]
const designs=new Map(Object.entries({'城南旧事':4,'时间简史':0,'原则':1,'百年孤独':3,'设计心理学':5,'深入理解计算机系统':1,'计算机程序的构造和解释':0,'算法设计与分析':5,'机器学习':3}))
const index=computed(()=>designs.get(props.book.title)??themes.findIndex(([name])=>props.book.title.startsWith(name)))
const theme=computed(()=>themes[index.value<0?props.book.title.codePointAt(0)%6:index.value])
</script>
<template>
<div class="jacket" :style="{background:theme[1],color:theme[2]}" aria-hidden="true">
<b :style="{fontSize:book.title.length>6?'11px':'13px'}">{{book.title}}</b>
<svg viewBox="0 0 100 76" fill="none" stroke="currentColor" stroke-width="1.3">
<g v-if="index===0">
<g v-for="a in 4" :key="a"><path v-for="b in 5" :key="b" :d="'M12 '+(a*16-2)+' L50 '+(b*14-4)+' L88 '+(a*16-2)" opacity=".5"/><circle v-for="x in [12,88]" :key="x" :cx="x" :cy="a*16-2" r="4" fill="currentColor"/></g>
<circle v-for="b in 5" :key="b" cx="50" :cy="b*14-4" r="4" fill="currentColor"/>
</g>
<g v-else-if="index===1"><path v-for="n in 7" :key="n" :d="'M8 '+(14+n*7)+' l42 -14 42 14 -42 14Z'" :fill="theme[1]"/></g>
<g v-else-if="index===2"><circle cx="70" cy="18" r="13" fill="#bb542f" stroke="none"/><path v-for="n in 10" :key="n" :d="'M-5 '+(n*5+22)+' q30 -19 60 0 T115 '+(n*5+22)"/><path d="M13 34V24L24 14L35 24V34Z" fill="currentColor"/></g>
<g v-else-if="index===3"><path v-for="n in 10" :key="n" d="M-20 63 C20 63 14 8 38 8 S55 63 95 63" :transform="'translate('+(n*4-10)+' 0)'"/></g>
<g v-else-if="index===4"><circle cx="35" cy="27" r="22" fill="currentColor"/><path v-for="n in 8" :key="n" d="M0 76V12L6 3L12 12V76Z M6 20V35" :transform="'translate('+(12*n-10)+' '+(n*23%42)+')'" :fill="theme[1]"/></g>
<g v-else><path v-for="n in 15" :key="n" :d="'M'+(5+n*5)+' 69 L50 5 L'+(n*5+7)+' 69'" :transform="'rotate('+(n*8)+' 50 40)'"/></g>
</svg>
</div>
</template>
<style scoped>
.jacket{position:relative;flex:none;width:82px;height:114px;overflow:hidden;border-radius:2px 5px 5px 2px;box-shadow:0 3px 7px #092d2926,inset 5px 0 #0002,inset 6px 0 #fff3;margin:0 7px 0 2px}
.jacket b{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden;margin:10px 5px 0 11px;line-height:1.33}
.jacket svg{position:absolute;bottom:3px;width:94%;right:0}

</style>
