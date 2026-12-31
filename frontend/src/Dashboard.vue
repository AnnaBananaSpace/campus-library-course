<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { LineChart, PieChart, BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

const props = defineProps({ research:Boolean, data: { type: Object, required: true } })
echarts.use([LineChart, PieChart, BarChart, GridComponent, TooltipComponent, CanvasRenderer])

const line = ref(), pie = ref(), bar = ref()
const plots = []
let resize
const palette = ['#087f85','#7461ed','#ff9860','#38bfa0','#e55a94','#528bfc']
const stats = props.research ? [
  ['projects','科研项目','book'],['papers','论文总数','loans'],['active','进行中项目','active'],['this_year','今年发表','trend']
] : [
  ['books', '馆藏书目', 'book'],
  ['loans', '借阅总量', 'loans'],
  ['active', '当前在借', 'active'],
  ['this_year', '本年借阅', 'trend'],
]
function render() {
  if (!plots.length) return
  const { trend, categories, ranking } = props.data
  const fade=(a,b,x=0)=>new echarts.graphic.LinearGradient(0,0,x,1-x,[{offset:0,color:a},{offset:1,color:b}])
  const grid = { top: 31, bottom: 30, left: 42, right: 22 }
  const axis = { axisLine: { lineStyle: { color: '#ccdcd7' } }, axisLabel: { color: '#526762' } }
  plots[0].setOption({ color: palette, tooltip: { trigger: 'axis' }, grid,
    xAxis: { ...axis, type: 'category', data: trend.map(x => x.year) },
    yAxis: { ...axis, type: 'value', minInterval: 1, splitLine:{lineStyle:{type:'dashed',color:'#e3eaf3'}} },
    series: [{ type: 'line', data: trend.map(x => x.count), smooth: true, symbolSize: 8,
      areaStyle: { color:fade('#18c5bd77','#5d85ff04') }, label:{show:true,position:'top',color:'#27526a',fontWeight:600},lineStyle: { width: 4,color:fade('#00ba99','#6857ef',1),shadowBlur:9,shadowColor:'#338eb833' } }] })
  plots[1].setOption({ color: palette, tooltip: { trigger: 'item' }, series: [{
    type: 'pie', radius: ['51%', '74%'], center: ['50%','50%'], data: categories.filter(x => x.value),
    label: { color: '#304d46', formatter: '{b}\n{c}' }, itemStyle: { borderRadius:6,borderWidth: 3, borderColor: '#fff' } }] })
  plots[2].setOption({ color: palette, tooltip: { trigger: 'axis' }, grid: { ...grid, left: 86 },
    xAxis: { ...axis, type: 'value', minInterval: 1, splitLine:{lineStyle:{type:'dashed',color:'#e3eaf3'}} },
    yAxis: { ...axis, type: 'category', inverse: true, data: ranking.map(x => x.name) },
    series: [{ type: 'bar', showBackground:true,backgroundStyle:{color:'#f2f6fa',borderRadius:10},barMaxWidth: 17, data: ranking.map((x,i)=>({value:x.value,itemStyle:{color:i%2?fade('#6956ec','#ac91ff',1):fade('#007f82','#2edac0',1)}})),
      itemStyle: { borderRadius: 10 } }] })
}
onMounted(() => {
  for (const node of [line.value, pie.value, bar.value]) plots.push(echarts.init(node))
  resize = new ResizeObserver(() => plots.forEach(plot => plot.resize()))
  for (const node of [line.value, pie.value, bar.value]) resize.observe(node)
  render()
})
watch(() => props.data, render)
onBeforeUnmount(() => { resize?.disconnect(); plots.forEach(plot => plot.dispose()) })
</script>

<template>
  <div class="metrics">
    <article v-for="(metric,i) in stats" :key="metric[0]" class="metric">
      <span class="metric-icon" :class="metric[2]" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
          <path v-if="i===0" d="M5 4h13v16H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2m-2 13a2 2 0 0 1 2-2h12M8 8h6"/>
          <path v-else-if="i===1" d="M5 5h14v14H5zM8 9h8m-8 4h8m-8 3h4"/>
          <path v-else-if="i===2" d="M7 7H3V3m0 4a9 9 0 1 1 1.4 11M12 7v5l3 2"/>
          <path v-else d="M4 18V6m0 12h16M7 14l4-4 3 2 5-6"/>
        </svg>
      </span>
      <span>{{ metric[1] }}</span><strong>{{ data.stats[metric[0]] }}</strong>
    </article>
  </div>
  <div class="plots">
    <section class="panel trend-panel"><h2>{{ research ? '近五年论文发表趋势' : '近五年借阅趋势' }}</h2><div ref="line" class="chart" aria-label="五年趋势折线图"></div></section>
    <section class="panel"><h2>{{ research ? '项目类别分布' : '馆藏分类分布' }}</h2><div class="ring"><div v-if="data.categories.some(x=>x.value)" class="ring-text"><b>{{data.categories.reduce((a,x)=>a+Number(x.value),0)}}</b>{{research?'项目':'书目'}}</div><div ref="pie" class="chart" aria-label="分类分布环形图"></div></div><p v-if="!data.categories.some(row => row.value)" class="empty-note">{{ research ? '暂无项目' : '暂无馆藏' }}</p></section>
    <section class="panel ranking-panel"><h2>{{ research ? '负责人项目数量排行' : '责任人登记书目排行' }}</h2><div ref="bar" class="chart" aria-label="负责人排行柱状图"></div></section>
    <section class="panel recent">
      <h2>近期操作</h2>
      <div v-for="row in data.logs" :key="row.id" class="audit">
        <span class="audit-dot"></span><div><strong>{{ row.action }}</strong><span>{{ row.actor }} · {{ row.subject }}</span></div>
        <time>{{ row.created_at }}</time>
      </div>
      <p v-if="!data.logs.length" class="empty-note">暂无操作</p>
    </section>
  </div>
</template>
