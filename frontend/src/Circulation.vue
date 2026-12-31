<script setup>
import {ref,computed,onMounted,onUnmounted} from 'vue'
import {ElMessage, ElMessageBox} from 'element-plus'
import BookJacket from './BookJacket.vue'
import {api} from './api'
const props=defineProps({staff:Boolean,initial:String})
const snapshot=ref({copies:[],holds:[]}), readers=ref([]), selected=ref(0), person=ref(null)
const search=ref(props.initial||''), waiting=ref(false), error=ref(''), view=ref('all'), queueView=ref('current')
const tags={free:'可借',loan:'借出',ready:'待取',repair:'维修',archived:'下架',waiting:'排队',expired:'已过期',cancelled:'已取消',claimed:'已领取'}
const kinds={free:'success',ready:'warning',loan:'primary',repair:'danger',waiting:'info'}
const active=h=>['ready','waiting'].includes(h.state)
const code=id=>'C'+String(id).padStart(6,'0')
const books=computed(()=>{
  const map=new Map()
  for(const c of snapshot.value.copies){
    if(!map.has(c.book_id)) map.set(c.book_id,{id:c.book_id,title:c.title,isbn:c.isbn,archived:c.archived,items:[],free:0})
    const book=map.get(c.book_id)
    book.items.push(c)
    if(c.state==='free') book.free++
  }
  return [...map.values()]
})
const visible=computed(()=>books.value.filter(b=>[b.title,b.isbn,...b.items.map(c=>code(c.id))].some(x=>x.toLowerCase().includes(search.value.trim().toLowerCase()))))
const book=computed(()=>visible.value.find(x=>x.id===selected.value)||visible.value[0])
const holds=computed(()=>snapshot.value.holds.filter(h=>queueView.value==='all'||active(h)))
const openQueue=ref(null)
const pending=computed(()=>snapshot.value.holds.filter(active).length)
const expanded=computed(()=>openQueue.value??(pending.value>0))
const matched=computed(()=>{
 const q=search.value.trim().toUpperCase()
 return book.value?.items.filter(c=>!/^C[0-9]+$/.test(q)||code(c.id).includes(q))||[]
})
const copies=computed(()=>matched.value.filter(c=>view.value==='all'||view.value===c.state))
const totals=computed(()=>[
  ['可借单册',snapshot.value.copies.filter(c=>c.state==='free').length],
  [props.staff?'当前借出':'我在借的书',snapshot.value.copies.filter(c=>c.loan_id).length],
  [props.staff?'等待取书':'我的待取',snapshot.value.holds.filter(h=>h.state==='ready').length],
  [props.staff?'排队预约':'我的排队',snapshot.value.holds.filter(h=>h.state==='waiting').length]
])
let version=0
async function load(){
  const n=++version
  try {
    const data=await api('/circulation')
    if(n===version){snapshot.value=data; error.value=''}
  }catch(e){if(n===version)error.value=e.message}
}
let timer
onMounted(async()=>{
  timer=setInterval(()=>{if(!waiting.value&&!document.hidden)load()},30000)
  if(props.staff)try{readers.value=(await api('/readers')).items}catch(e){ElMessage.error(e.message)}
  await load()
})
onUnmounted(()=>{clearInterval(timer);version++})
async function perform(label,path,method,data){
  if(waiting.value)return
  try{await ElMessageBox.confirm(label,'确认流通操作',{confirmButtonText:'确认',cancelButtonText:'取消'})}catch{return}
  waiting.value=true
  try{
    const result=await api(path,{method,data})
    ElMessage.success(result.state==='ready'?'已留书，请在 48 小时内取书':result.state==='waiting'?'已加入排队':'操作已完成')
  }catch(e){ElMessage.error(e.message)}
  finally{await load();waiting.value=false}
}
function reserve(){
 const b=book.value
 const who=readers.value.find(r=>r.id===person.value)
 if(props.staff&&!who)return ElMessage.warning('请先选择读者')
 perform('为'+(who?.display_name||'自己')+'预约《'+b.title+'》？','/holds','POST',{book_id:b.id,...(who?{reader_id:who.id}:{})})
}
function checkout(c,reader=person.value){
 const who=readers.value.find(r=>r.id===reader)
 if(!who)return ElMessage.warning('请先选择读者')
 const due=new Date(snapshot.value.today+'T00:00:00Z')
 due.setUTCDate(due.getUTCDate()+30)
 const copy_id=c.copy_id||c.id
 perform('将《'+c.title+'》单册 '+code(copy_id)+' 借给'+who.display_name+'，借期 30 天？','/loans','POST',
   {book_id:c.book_id,reader_id:reader,copy_id,due_on:due.toISOString().slice(0,10)})
}
</script>

<template>
<div class="flow" v-loading="waiting">
  <el-alert v-if="error" type="error" :title="error"/>
  <div class="facts"><div v-for="[label,num] in totals" :key="label"><span>{{label}}</span><strong>{{num}}</strong></div></div>
  <div class="deck">
    <section class="panel selection">
      <div class="step"><b>1</b><h2>选择图书</h2><small>{{visible.length}} 种</small></div>
      <el-input v-model="search" clearable aria-label="检索单册" placeholder="书名、ISBN 或单册号" @input="view='all'"/>
      <div class="titles">
        <button v-for="b in visible" :key="b.id" :class="{chosen:book?.id===b.id}" @click="selected=b.id;view='all'">
          <div class="thumb"><BookJacket :book="b"/></div><b>{{b.title}}</b><span>{{b.archived?'已下架':'可借 '+b.free+' / '+b.items.length}}</span>
        </button>
        <p v-if="!visible.length">没有匹配书目</p>
      </div>
    </section>
    <section class="panel inventory" v-if="book">
      <div class="step"><b>2</b><h2>办理单册业务</h2></div>
      <div class="bar"><div><h2>{{book.title}}</h2><small>ISBN {{book.isbn}}</small></div>
        </div>
      <div v-if="staff" class="readerbar"><strong>办理对象</strong>
        <el-select clearable v-model="person" aria-label="经办读者" placeholder="请选择读者" filterable style="width:166px">
          <el-option v-for="r in readers" :key="r.id" :value="r.id" :label="r.display_name"/>
        </el-select>
        <el-button type="primary" plain @click="reserve" :disabled="!!book.archived">代为预约</el-button>
        <small>借出或预约需选读者，归还、送修可直接办理</small>
      </div>
      <el-button v-else type="primary" @click="reserve" :disabled="!!book.archived">预约此书</el-button>
      <div class="tabs"><button v-for="s in ['all','free','loan','ready','repair']" :class="{on:view===s}" :key="s" @click="view=s">{{tags[s]||'全部'}} {{s==='all'?matched.length:matched.filter(c=>c.state===s).length}}</button></div>
      <el-table :data="copies" max-height="550" empty-text="暂无符合条件的单册">
        <el-table-column label="单册号" width="102"><template #default="{row}"><code>{{code(row.id)}}</code></template></el-table-column>
        <el-table-column label="状态" width="86"><template #default="{row}"><el-tag :type="kinds[row.state]||'info'">{{tags[row.state]}}</el-tag></template></el-table-column>
        <el-table-column label="借阅信息" min-width="155"><template #default="{row}"><span v-if="row.loan_id">{{row.borrower}}<br><small :class="{late:row.due_on<snapshot.today}">{{row.due_on}} {{row.due_on<snapshot.today?'已逾期':'到期'}}</small></span><small v-else>{{row.state==='repair'?'维修中':row.state==='ready'?'已留书':row.state==='free'?'空闲':'—'}}</small></template></el-table-column>
        <el-table-column label="操作" width="155" align="right"><template #default="{row}">
          <el-button v-if="staff&&row.state==='free'" size="small" type="primary" @click="checkout(row)">借出</el-button>
          <el-button v-if="staff&&['free','repair'].includes(row.state)" link @click="perform('确认更改单册 '+code(row.id)+' 的维修状态？','/copies/'+row.id,'PATCH',{condition:row.state==='free'?'repair':'good'})">{{row.state==='free'?'送修':'修复入库'}}</el-button>
          <el-button v-if="row.loan_id" link type="primary" :disabled="!!row.renewed_at||row.due_on<snapshot.today" @click="perform('将到期日推迟 14 天？','/loans/'+row.loan_id+'/renew','POST')">{{row.renewed_at?'已续借':'续借'}}</el-button>
          <el-button v-if="staff&&row.loan_id" size="small" type="primary" @click="perform('归还单册 '+code(row.id)+' 并递补预约？','/loans/'+row.loan_id,'PATCH',{return_book:true})">归还</el-button>
        </template></el-table-column>
      </el-table>
    </section>
    <section v-else class="panel inventory"><el-empty description="请更换关键词或清空搜索框"/></section>
  </div>
  <section class="panel queue">
    <div class="bar"><h2>{{staff?'全馆预约队列':'我的预约'}}</h2>
      <small>{{pending}} 条处理中</small>
      <el-radio-group v-if="expanded" v-model="queueView" size="small"><el-radio-button value="current">处理中</el-radio-button><el-radio-button value="all">全部记录</el-radio-button></el-radio-group>
      <el-button @click="load" size="small">刷新</el-button>
      <el-button type="primary" plain size="small" :aria-expanded="expanded" @click="openQueue=!expanded">{{expanded?'收起':'展开队列'}}</el-button>
    </div>
    <div v-if="expanded"><p>有空闲单册时立即留书，取书期限为 48 小时。归还、取消或超时后按预约顺序递补。有人排队时暂停续借。</p>
    <el-table :data="holds" max-height="320" empty-text="暂无预约。选择上方书目即可办理。">
      <el-table-column prop="title" label="书名" min-width="145"/>
      <el-table-column prop="reader" label="读者" width="120"/>
      <el-table-column label="进度" width="110"><template #default="{row}"><el-tag :type="kinds[row.state]||'info'">{{row.position?'第 '+row.position+' 位':tags[row.state]}}</el-tag></template></el-table-column>
      <el-table-column label="单册号" width="106"><template #default="{row}">{{row.copy_id?code(row.copy_id):'—'}}</template></el-table-column>
      <el-table-column label="取书截止 / 申请时间" min-width="180"><template #default="{row}">{{row.state==='ready'?row.expires_at:row.created_at}}</template></el-table-column>
      <el-table-column label="操作" width="156"><template #default="{row}">
        <el-button v-if="staff&&row.state==='ready'" type="primary" link @click="checkout(row,row.reader_id)">取书借出</el-button>
        <el-button v-if="active(row)" type="danger" link @click="perform('取消《'+row.title+'》预约？','/holds/'+row.id,'DELETE')">取消</el-button>
      </template></el-table-column>
    </el-table></div>
  </section>
</div>
</template>
<style scoped>
.flow{display:grid;gap:17px;min-width:0}.facts{display:grid;grid-template-columns:repeat(4,1fr);background:#123f35;color:white;border-radius:14px;padding:19px 0}
.facts div{display:flex;align-items:center;justify-content:space-between;padding:0 24px;gap:8px;border-right:1px solid #ffffff30}.facts div:last-child{border:0}.facts strong{font-size:26px;color:#bbf2d9}.facts span{font-size:14px}
.deck{display:grid;grid-template-columns:minmax(225px,27%) minmax(0,1fr);gap:16px}.panel{min-width:0}.titles{overflow:auto;max-height:319px;margin-top:9px}
.titles button{appearance:none;border:0;background:white;width:100%;text-align:left;padding:10px 12px;display:grid;gap:5px;color:#284d42;border-radius:8px;font-size:14px}.titles button:hover,.titles .chosen{background:#e4f5ec;color:#00674f}.titles .chosen{box-shadow:inset 3px 0 #038364}
small,.titles span,.queue p{color:#60766e;font-size:12px}.bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.bar>:first-child{margin-right:auto}.queue p{margin:10px 0 15px;line-height:1.7}.tabs{display:flex;flex-wrap:wrap;gap:5px;margin:16px 0 12px}.tabs button{background:#f3f7f6;border:none;color:#55716b;border-radius:6px;padding:7px 11px;font-size:13px}.tabs .on{background:#daefe9;color:#006954;font-weight:bold}.late{color:#b34624}.inventory code{font-size:13px;font-weight:bold;color:#21564c}


.flow{grid-template-columns:minmax(0,1fr)}
.facts{background:linear-gradient(110deg,#103e43,#155461 53%,#383b74);padding:14px 0}
.facts div{justify-content:center;gap:15px}
.facts strong{color:#fff;font-size:23px}
.facts span{color:#e0faf6}
.step,.readerbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.step{margin-bottom:16px}
.step b{background:#116b68;color:white;display:grid;place-items:center;width:25px;height:25px;border-radius:8px;font-size:14px}
.step small{margin-left:auto}
.inventory .bar{margin-bottom:12px}
.inventory .bar h2{font-size:20px;color:#133c55;margin-bottom:4px}
.readerbar{padding:12px;background:#eff6f8;border-radius:12px;font-size:14px}
.readerbar small{color:#436071}
.tabs button{border-radius:20px;padding:7px 14px}
.tabs .on{background:#135957;color:white}
.titles{max-height:565px;scrollbar-width:thin}
.titles button{grid-template-columns:35px 1fr;column-gap:10px;align-items:center;padding:10px;margin-bottom:3px}
.thumb{grid-row:1/3;width:34px;height:47px}
.thumb .jacket{transform:scale(.41);transform-origin:top left;margin:0;width:82px;height:114px}
.titles .chosen{background:#def4ec;box-shadow:inset 4px 0 #11967e}
.late{color:#bd3421;font-weight:600}
.inventory :deep(.el-table th.el-table__cell){background:#edf3f9;color:#40546b}
.inventory :deep(.el-table .el-button){font-size:13px}
.inventory :deep(.el-table td.el-table__cell){padding:10px 0}
.queue{border-left:4px solid #6478c7}

</style>
