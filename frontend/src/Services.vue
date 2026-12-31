<script setup>
import BookJacket from './BookJacket.vue'
import {ref,computed,onMounted} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {api} from './api'
const props=defineProps({page:String,staff:Boolean})
const emit=defineEmits(['detail','route','catalogue','updated'])
const desk=props.page==='desk', requests=props.page==='requests'
const data=ref({loans:[],holds:[],saved:[],picks:[],items:[]})
const busy=ref(false),error=ref(''),q=ref(''),filter=ref('all'),draft=ref(null)
const states={pending:'待处理',accepted:'已采纳',declined:'未采纳',withdrawn:'已撤回'}
const code=id=>'C'+String(id).padStart(6,'0')
const due=x=>x.remaining<0?'逾期 '+(-x.remaining)+' 天':x.remaining===0?'今天到期':'剩 '+x.remaining+' 天'
const matches=(...values)=>values.join(' ').toLowerCase().includes(q.value.trim().toLowerCase())
const overdue=x=>x.remaining<0
const soon=x=>x.remaining>=0&&x.remaining<=7
const unsent=x=>x.remaining<=7&&!x.reminded
const tests={all:()=>true,overdue,soon,unsent}
const buckets=computed(()=>Object.entries({all:'全部在借',overdue:'已逾期',soon:'七天内到期',unsent:'今日待提醒'}).map(([id,label])=>({id,label,count:data.value.loans.filter(tests[id]).length})))
const loans=computed(()=>data.value.loans.filter(x=>tests[filter.value]?.(x)&&matches(x.title,x.isbn,x.reader,code(x.copy_id))).sort((a,b)=>a.remaining-b.remaining))
const list=computed(()=>data.value.items.filter(x=>(filter.value==='all'||x.state===filter.value)&&matches(x.title,x.author,x.reader,x.isbn)))
const readerSaved=computed(()=>data.value.saved.filter(x=>matches(x.title,x.author,x.category)))
function current(id){
 if(data.value.loans.some(x=>x.book_id===id))return '在借'
 const hold=data.value.holds.find(h=>h.book_id===id)
 return hold?(hold.state==='ready'?'待取书':'已预约'):''
}
const readies=computed(()=>data.value.holds.filter(x=>x.state==='ready').length)
async function load(){
 busy.value=true
 try{data.value=await api(requests?'/suggestions':'/services');error.value='';emit('updated')}
 catch(e){error.value=e.message}
 finally{busy.value=false}
}
onMounted(load)
async function act(path,method,body,message,confirm){
 if(busy.value)return
 if(confirm)try{await ElMessageBox.confirm(confirm,'确认操作',{confirmButtonText:'确认',cancelButtonText:'取消'})}catch{return}
 busy.value=true
 try{
  const result=await api(path,{method,data:body})
  draft.value=null
  ElMessage.success(result.state==='ready'?'已留书，请在 48 小时内领取':result.state==='waiting'?'已加入预约队列':message)
  await load()
 }catch(e){ElMessage.error(e.message)}
 finally{busy.value=false}
}
function submit(){
 const x=draft.value
 if(props.staff){
  if(!x.reply.trim())return ElMessage.warning('请填写回复内容')
  return act('/suggestions/'+x.id,'PATCH',{state:x.state,reply:x.reply},'读者已可查看回复')
 }
 if(!x.title.trim()||!x.author.trim()||!x.reason.trim())return ElMessage.warning('请填写书名、作者和推荐理由')
 return act('/suggestions','POST',x,'荐购已提交')
}
function exportList(){
 const csv=[['单册号','书名','读者','到期日','状态','最近提醒','已读时间'],...loans.value.map(x=>[code(x.copy_id),x.title,x.reader,x.due_on,due(x),x.sent_at,x.seen_at])]
 const escape=v=>'"'+String(v??'').replace(/^\s*[=+@\-\t\r\n]/,"'$&").replaceAll('"','""')+'"'
 const file=new Blob(['\ufeff'+csv.map(row=>row.map(escape).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'})
 const a=document.createElement('a');a.href=URL.createObjectURL(file);a.download='借阅跟进清单.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
</script>

<template>
<div class="services" v-loading="busy">
<el-alert v-if="error" type="error" :title="error" :closable="false"/>
<template v-if="desk">
<div class="buckets">
<button v-for="(x,i) in buckets" :aria-pressed="filter===x.id" :class="{on:filter===x.id}" :key="x.id" @click="filter=x.id">
<span>{{x.label}}</span><strong>{{x.count}}</strong>
<svg aria-hidden="true" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7">
<path :d="['M5 4h14v16H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2M3 18q0-2 2-2h14M8 8h7','M12 3 2 21h20ZM12 10v4m0 3v.2','M4 5h16v16H4ZM8 3v4m8-4v4M4 10h16M9 15l2 2 4-4','M5 11a7 7 0 0 1 14 0v3l2 4H3l2-4ZM10 21h4M12 2v2'][i]"/></svg>
</button></div>
<section class="panel follow">
<div class="bar"><h2>{{buckets.find(x=>x.id===filter)?.label}}<small>{{loans.length}} 条 · 按到期日从早到晚</small></h2>
<el-input v-model="q" clearable aria-label="检索借阅" placeholder="读者、书名、单册号或 ISBN"/><el-button @click="load">刷新</el-button><el-button type="primary" :disabled="!loans.length" @click="exportList">导出清单（{{loans.length}}）</el-button></div>
<div class="dueRow headings"><span>书名 / 单册号</span><span>读者</span><span>到期情况</span><span>提醒进度</span><span>办理</span></div>
<article v-for="row in loans" :key="row.id" class="dueRow">
<div class="volume"><div class="miniBook"><BookJacket :book="row"/></div><div><button class="book-link" @click="emit('detail',row.book_id)">{{row.title}}</button><small>{{code(row.copy_id)}}</small></div></div>
<span class="borrower">{{row.reader}}</span>
<div><span class="deadline" :class="{expired:overdue(row),soon:soon(row)}">{{due(row)}}</span><small>{{row.due_on}} 到期</small></div>
<div class="receipt" :class="{read:row.seen_at,needed:unsent(row)&&!row.sent_at}">{{row.seen_at?'读者已读':row.sent_at?'已发 · 待读':unsent(row)?'待发送':'未到提醒期'}}<small v-if="row.sent_at">{{row.sent_at}} 发送</small></div>
<div class="actions"><el-button v-if="unsent(row)" type="primary" @click="act('/loans/'+row.id+'/reminder','POST',null,'已发送站内提醒','提醒'+row.reader+'归还《'+row.title+'》？')">站内提醒</el-button>
<small v-else-if="row.reminded">今日已提醒</small>
<el-button @click="act('/loans/'+row.id,'PATCH',{return_book:true},'已归还','确认已收到单册 '+code(row.copy_id)+'《'+row.title+'》？')">归还</el-button></div>
</article>
<el-empty v-if="!loans.length&&!busy" :image-size="70" :description="q?'未找到匹配的借阅记录':filter==='unsent'?'今天没有需要提醒的借阅':'当前分组暂无记录'"/>
<p class="note">逾期或七天内到期可发送站内提醒，每笔每天一次。读者在「我的书房」查看。导出仅包含当前筛选结果。</p>
</section>
</template>
<template v-else-if="requests">
<section class="panel">
<div class="bar"><el-input v-model="q" clearable placeholder="搜索书名、作者或 ISBN"/><el-select v-model="filter" style="width:130px"><el-option label="全部进度" value="all"/><el-option v-for="(s,k) in states" :value="k" :label="s" :key="k"/></el-select><el-button @click="load">刷新</el-button><el-button v-if="!staff" type="primary" @click="draft={title:'',author:'',isbn:'',reason:''}">提交荐购</el-button></div>
<el-empty v-if="!list.length" :description="q||filter!=='all'?'没有符合条件的申请':staff?'暂无读者提交荐购':'没找到想读的书？提交书名和作者，馆员会在这里回复。'"/>
<article v-for="x in list" :key="x.id" class="line">
<BookJacket :book="x"/><div class="desc"><strong>{{x.title}}</strong>　<el-tag :type="x.state==='pending'?'warning':x.state==='accepted'?'success':'info'">{{states[x.state]}}</el-tag>
<small>{{x.author}}　{{x.isbn||'未填 ISBN'}}　·　{{x.reader}}　{{x.submitted_at}}</small>
<p>{{x.reason}}</p><p class="reply" v-if="x.reply">{{x.reviewer}} · {{x.decided_at}}<br>{{x.reply}}</p></div>
<el-button v-if="x.state==='pending'&&staff" @click="draft={id:x.id,title:x.title,state:'accepted',reply:''}">处理申请</el-button>
<el-button v-else-if="x.state==='pending'" @click="act('/suggestions/'+x.id,'PATCH',{state:'withdrawn'},'已撤回','确认撤回这条荐购？')">撤回</el-button>
<el-button v-else-if="x.book_id" @click="emit('detail',x.book_id)">查看馆藏</el-button>
<el-button v-else-if="staff&&x.state==='accepted'" @click="emit('catalogue',x)">登记入库</el-button>
</article></section>
<el-dialog :model-value="!!draft" :title="staff?'回复荐购 · '+draft?.title:'推荐一本新书'" width="min(500px,92vw)" @close="draft=null" destroy-on-close>
<el-form v-if="draft" label-position="top">
<template v-if="!staff"><el-form-item required label="书名"><el-input v-model="draft.title" maxlength="160"/></el-form-item><el-form-item required label="作者"><el-input v-model="draft.author" maxlength="100"/></el-form-item><el-form-item label="ISBN（选填，填写后可追踪入库）"><el-input v-model="draft.isbn" maxlength="20"/></el-form-item></template>
<el-radio-group v-else v-model="draft.state"><el-radio value="accepted">采纳</el-radio><el-radio value="declined">暂不采纳</el-radio></el-radio-group>
<el-form-item v-if="staff" required label="回复内容"><el-input v-model="draft.reply" type="textarea" :rows="3" show-word-limit maxlength="250"/></el-form-item>
<el-form-item v-else required label="推荐理由"><el-input v-model="draft.reason" type="textarea" :rows="3" show-word-limit maxlength="250"/></el-form-item>
</el-form><template #footer><el-button @click="draft=null">取消</el-button><el-button type="primary" :loading="busy" @click="submit">{{staff?'确认回复':'提交申请'}}</el-button></template>
</el-dialog>
</template>
<template v-else>
<div class="banner"><div><b>我的阅读进度</b><h2>在借 {{data.loans.length}} 本　待取 {{readies}} 本</h2><span>逾期 {{data.loans.filter(overdue).length}} 本　·　未读提醒 {{data.loans.filter(x=>x.sent_at&&!x.seen_at).length}} 条</span></div>
<div><el-button @click="emit('route','books')">浏览目录</el-button><el-button @click="emit('route','requests')">新书荐购</el-button></div></div>
<div class="cols"><div>
<section class="panel"><h2>借阅与取书 <el-button link @click="load">刷新</el-button></h2>
<p class="note" v-if="!data.loans.length&&!data.holds.length">暂无在借图书和预约。可以从下方推荐中挑选一本。</p>
<article class="line" v-for="h in data.holds" :key="'h'+h.id"><div class="desc"><strong>{{h.title}}</strong><small>{{h.state==='ready'?'待取 · '+code(h.copy_id)+' · '+h.expires_at+' 前领取':'预约排队中'}}</small></div><el-button link @click="emit('route','circulation')">查看预约</el-button></article>
<article class="line" v-for="x in data.loans" :key="x.id"><div class="desc"><button class="book-link" @click="emit('detail',x.book_id)">{{x.title}}</button>
<small :class="{red:overdue(x)}">{{due(x)}} · {{x.due_on}}　{{code(x.copy_id)}}</small>
<p v-if="x.sent_at&&!x.seen_at" class="reply">馆员提醒你及时归还本书。<el-button link type="primary" @click="act('/loans/'+x.id+'/reminder','PATCH',null,'已确认')">知道了</el-button></p>
</div><el-button v-if="!overdue(x)" :disabled="!!x.renewed_at||!!x.queued" @click="act('/loans/'+x.id+'/renew','POST',null,'续借成功','确认延长借期 14 天？')">{{x.renewed_at?'已续借':x.queued?'有人排队':'续借 14 天'}}</el-button></article>
</section>
<section class="panel"><h2>想读清单 · {{data.saved.length}}</h2>
<el-input v-if="data.saved.length" v-model="q" placeholder="在清单中查找" clearable style="margin-top:12px"/>
<p v-if="!readerSaved.length" class="note">{{q?'清单中没有匹配的书':'在目录中点击「想读」，喜欢的书就会保存在这里。'}}</p>
<article v-for="x in readerSaved" :key="x.id" class="line"><div class="desc"><button class="book-link" @click="emit('detail',x.id)">{{x.title}}</button><small>{{x.author}} · {{x.archived?'下架':'可借 '+x.available+' 册'}}</small></div><el-button link @click="act('/shelf/'+x.id,'DELETE',null,'已移出清单')">移除</el-button>
<el-button v-if="!x.archived" :disabled="!!current(x.id)" type="primary" plain @click="act('/holds','POST',{book_id:x.id},'预约成功','预约《'+x.title+'》？')">{{current(x.id)||(x.available?'预约':'排队')}}</el-button></article>
</section></div>
<section class="panel"><h2>为你挑选</h2><p class="note">优先推荐想读清单中的同类书，再按借阅热度排序。</p>
<p v-if="!data.picks.length" class="note">暂时没有新的可借推荐。</p>
<article class="line" v-for="(x,i) in data.picks" :key="x.id"><div class="spine" :class="'s'+i">{{x.category.slice(0,2)}}</div><div class="desc"><button class="book-link" @click="emit('detail',x.id)">{{x.title}}</button><small>{{x.similar?'同类推荐':'借阅 '+x.popularity+' 次'}} · 可借 {{x.available}} 册</small><el-button link type="primary" @click="act('/shelf/'+x.id,'PUT',null,'已加入想读')">＋ 想读</el-button></div></article>
</section></div>
</template>
</div></template>
<style scoped>
.services{font-size:14px}.bar,.line,.banner{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.bar{margin-bottom:16px}.bar .el-input{flex:1;min-width:170px}.bar .el-button,.line .el-button{margin-left:0}.buckets,.cols{display:grid;gap:16px;grid-template-columns:repeat(4,1fr);margin-bottom:18px}.buckets button{background:white;text-align:left;padding:17px 20px;border:1px solid #d9e8df;border-radius:12px;color:#45645d}.buckets button.on,.banner{background:#103f37;color:white}.buckets strong{display:block;font-size:28px;margin-top:5px}.buckets button:hover{border-color:#14987d}.line{padding:15px 0;border-bottom:1px solid #e8efec}.line:last-child{border:0}.desc{flex:1;min-width:140px;overflow-wrap:anywhere}.note,small{font-size:13px;display:block;color:#58706a;line-height:1.7;margin-top:6px}.red{color:#ac3928}.banner{justify-content:space-between;border-radius:15px;padding:24px 28px;margin-bottom:17px;background:linear-gradient(115deg,#103b35,#146656)}.banner h2{font-size:26px;margin:8px 0}.banner b,.banner span{color:#c5eee0}.cols{grid-template-columns:minmax(0,1.55fr) minmax(255px,1fr);align-items:start}.panel+.panel{margin-top:16px}.reply{padding:10px 12px;border-radius:8px;background:#eef7f3;line-height:1.65}.line p{margin-top:8px}.spine{padding:12px 14px;color:white;writing-mode:vertical-rl;border-left:4px solid #0002;border-radius:2px 6px 6px 2px;background:#39756b;letter-spacing:4px}.s1{background:#94644a}.s2{background:#456885}.s3{background:#675a7c}


.buckets button{--accent:#096b71;--wash:#d6f6ee;position:relative;border:1px solid #e2e9ef;border-radius:16px;background:linear-gradient(115deg,#fff,var(--wash));color:#425462;box-shadow:0 5px 16px #18324308}
.buckets button:nth-child(2){--accent:#bc3944;--wash:#ffe2e4}
.buckets button:nth-child(3){--accent:#ab5a09;--wash:#ffedcf}
.buckets button:nth-child(4){--accent:#6548c6;--wash:#e8e2ff}
.buckets button.on,.buckets button:hover{background:linear-gradient(115deg,#fff,var(--wash));border-color:var(--accent);color:var(--accent)}
.buckets button.on{box-shadow:inset 0 0 0 1px var(--accent);font-weight:700}
.buckets strong{color:var(--accent);font:700 30px Arial;margin-top:6px}
.buckets svg{position:absolute;right:15px;top:calc(50% - 19px);width:38px;padding:8px;color:var(--accent);background:#ffffffbd;border-radius:12px}
.follow{border:0;border-radius:17px;box-shadow:0 5px 18px #2036640c}
.follow .bar h2{margin-right:auto}.follow .bar small{font-weight:400}
.follow .bar .el-input{max-width:380px}
.dueRow{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(90px,.8fr) minmax(126px,1fr) minmax(150px,1.15fr) 174px;align-items:center;gap:12px;padding:15px 14px;border-bottom:1px solid #e9eff4;overflow-wrap:anywhere;color:#33495e}
.dueRow:hover{background:#f7fbfd}.headings,.headings:hover{background:#edf3f8;padding-block:12px;font-size:13px;font-weight:bold;border-radius:10px}.headings span:last-child{text-align:right}
.volume,.actions{display:flex;align-items:center;gap:14px}.actions{justify-content:flex-end;gap:10px}.actions .el-button{margin:0}.actions small{margin:0}
.volume .book-link{color:#153d58;font-size:15px;text-align:left}.deadline{background:#e4f7ef;color:#076a56;font-weight:bold;padding:4px 9px;border-radius:7px;font-size:13px}.expired{background:#ffeaed;color:#b12737}.soon{background:#fff1d9;color:#98530a}
.receipt{color:#637381}.needed{color:#6548c6}.read{color:#00715c}.follow .note{margin-top:16px}



</style>

