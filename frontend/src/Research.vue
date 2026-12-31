<script setup>
import {ref,computed,onMounted} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import Dashboard from './Dashboard.vue'
import {api} from './api'
const props=defineProps({page:String})
const projects=props.page==='projects', label=projects?'项目':'论文'
const db=ref(null),busy=ref(false),error=ref(''),search=ref(''),cat=ref(''),state=ref(''),desc=ref(true)
const only=ref(false),detail=ref(null),form=ref(null),edit=ref(false),file=ref(null),saving=ref(false)
const cats=['国家级','省部级','校级','横向'],states=['进行中','已结题','延期','终止']
const fields={id:'编号',title:'名称',category:'类别',leader:'负责人',start_date:'开始日期',end_date:'截止日期',budget:'预算（万元）',status:'状态',authors:'作者',journal:'期刊 / 会议',publication_year:'发表年份',doi:'DOI',project_id:'所属项目编号',representative:'代表作',attachment_name:'PDF 附件',created_at:'创建时间'}
async function load(){
 busy.value=true
 try{db.value=await api('/research');error.value=''}
 catch(e){error.value=e.message}finally{busy.value=false}
}
onMounted(load)
const parent=x=>db.value.projects.find(p=>p.id===x.project_id)
const linked=x=>db.value.papers.filter(p=>p.project_id===x.id)
const rows=computed(()=>db.value[props.page].filter(x=>{
 const p=projects?x:parent(x)
 return (!cat.value||cat.value===p?.category)&&(!state.value||state.value===p?.status)&&(!only.value||x.representative)&&
 [x.title,x.id,x.authors,x.doi,p?.title,p?.leader,...(projects?linked(x).flatMap(r=>[r.title,r.authors]):[])].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
}).sort((a,b)=>{const key=projects?'start_date':'publication_year';return (desc.value?-1:1)*String(a[key]).localeCompare(String(b[key]))}))
const summary=computed(()=>{
 const {projects:p,papers:r,year:y,logs,leaders}=db.value
 return {logs,stats:{projects:p.length,papers:r.length,active:p.filter(x=>x.status==='进行中').length,this_year:r.filter(x=>x.publication_year===y).length},
 trend:Array.from({length:5},(_,i)=>({year:y-4+i,count:r.filter(x=>x.publication_year===y-4+i).length})),
 categories:cats.map(name=>({name,value:p.filter(x=>x.category===name).length})),
 ranking:leaders.map(u=>({name:u.name,value:p.filter(x=>x.leader_id===u.id).length})).sort((a,b)=>b.value-a.value)}
})
function open(x){
 edit.value=!!x;file.value=null
 form.value=x?{...x,representative:!!x.representative}:projects?{id:'',title:'',category:'校级',status:'进行中',leader_id:db.value.leaders[0]?.id,budget:'0.00'}:{title:'',authors:'',journal:'',publication_year:db.value.year,representative:false,project_id:null}
}
async function save(){
 const x=form.value
 if(!x.title.trim()||(projects?(!x.id.trim()||!x.start_date||!x.end_date):(!x.authors.trim()||!x.journal.trim())))return ElMessage.warning('请填写所有必填项')
 if(projects&&x.end_date<x.start_date)return ElMessage.warning('截止日期早于开始日期')
 if(file.value&&(file.value.size>5242880||!file.value.name.toLowerCase().endsWith('.pdf')))return ElMessage.warning('请选择不超过 5 MiB 的 PDF')
 saving.value=true
 try{
 const path='/'+props.page
 const r=await api(path+(edit.value?'/'+encodeURIComponent(x.id):''),{method:edit.value?'PUT':'POST',data:x})
 x.id=r.id;edit.value=true
 if(file.value)try{await api(path+'/'+r.id+'/attachment',{method:'POST',file:file.value})}
 catch(e){await load();return ElMessage.error('记录已保存，附件上传失败。'+e.message)}
 form.value=null;await load();ElMessage.success('已保存')
 }catch(e){ElMessage.error(e.message)}finally{saving.value=false}
}
async function remove(x){
 try{await ElMessageBox.confirm('删除《'+x.title+'》及附件？','确认删除');await api('/'+props.page+'/'+x.id,{method:'DELETE'});await load()}
 catch(e){if(e.message)ElMessage.error(e.message)}
}
async function download(x){
 try{const blob=await api((x.category?'/projects/':'/papers/')+x.id+'/attachment',{download:true})
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=x.attachment_name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)}
 catch(e){ElMessage.error(e.message)}
}
</script>
<template>
<section v-loading="busy" :class="{funds:projects}">
<nav v-if="projects&&db" class="summaries" aria-label="按项目状态查看">
<button v-for="(v,i) in ['',...states]" :key="v" :aria-pressed="(state||'')===v" @click="state=v">
<span>{{v||'全部项目'}}</span><strong>{{db.projects.filter(x=>!v||x.status===v).length}}</strong>
<svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path :d="['M3 5h7l2 3h9v12H3ZM3 11h18','M4 19V5m0 14h16M8 14l4-5 3 2 5-7','M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M8 12l3 3 5-6','M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 7v6l4 2','M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M9 9l6 6M9 15l6-6'][i]"/></svg>
</button></nav>
<el-alert v-if="error" :title="error" type="error" :closable="false"/>
<div class="tools"><el-button @click="load">刷新数据</el-button>
<template v-if="page!=='research'">
<el-input style="width:240px" v-model="search" clearable placeholder="项目名称、编号、论文或作者"/>
<el-select v-model="cat" clearable placeholder="项目类别" style="width:125px"><el-option v-for="v in cats" :key="v" :value="v"/></el-select>
<el-select v-if="!projects" v-model="state" clearable placeholder="项目状态" style="width:125px"><el-option v-for="v in states" :key="v" :value="v"/></el-select>
<el-checkbox v-if="!projects" v-model="only">只看代表作</el-checkbox>
<el-button @click="desc=!desc">{{projects?'开始日期':'发表年份'}} {{desc?'↓':'↑'}}</el-button>
<el-button v-if="projects" @click="search=cat=state='';desc=true">重置</el-button>
<el-button type="primary" @click="open(null)">新增{{label}}</el-button>
</template></div>
<template v-if="db">
<Dashboard v-if="page==='research'" research :data="summary"/>
<div v-else class="panel">
<h2>{{label}}列表 · {{rows.length}} 条</h2>
<el-table :data="rows" stripe empty-text="没有符合条件的记录">
<el-table-column :label="label+'名称'" min-width="210"><template #default="{row:x}">
<button class="name" @click="detail=x">{{x.title}}</button><div class="sub">{{projects?x.id:parent(x)?.title||'未关联项目'}}</div>
</template></el-table-column>
<template v-if="projects">
<el-table-column label="类别" min-width="90"><template #default="{row}"><span class="tag" :class="'c'+cats.indexOf(row.category)">{{row.category}}</span></template></el-table-column>
<el-table-column prop="leader" label="负责人" min-width="108"/>
<el-table-column label="项目周期" min-width="125"><template #default="{row}">{{row.start_date}}<div class="sub">至 {{row.end_date}}</div></template></el-table-column>
<el-table-column label="预算（万元）" align="right" min-width="115"><template #default="{row}"><b>{{Number(row.budget).toFixed(2)}}</b></template></el-table-column>
<el-table-column label="状态" align="center" min-width="92"><template #default="{row}"><span class="phase" :class="'s'+states.indexOf(row.status)">{{row.status}}</span></template></el-table-column>
<el-table-column label="关联论文" align="center" min-width="94"><template #default="{row}"><button class="papers" @click="detail=row">{{linked(row).length}} 篇 ›</button></template></el-table-column>
</template>
<template v-else><el-table-column prop="authors" label="作者" min-width="125"/><el-table-column prop="journal" label="期刊 / 会议" min-width="120"/>
<el-table-column prop="publication_year" label="年份" width="75"/><el-table-column label="代表作" width="80"><template #default="{row}">{{row.representative?'★ 是':'—'}}</template></el-table-column></template>
<el-table-column label="操作" width="114" align="center"><template #default="{row}"><el-button link type="primary" @click="open(row)">编辑</el-button><el-button link type="danger" @click="remove(row)">删除</el-button></template></el-table-column>
</el-table></div>
<el-dialog :model-value="!!detail" @close="detail=null" title="档案详情" width="min(680px,94vw)">
<template v-if="detail"><el-descriptions border :column="1"><template v-for="(v,k) in fields" :key="k">
<el-descriptions-item v-if="k in detail" :label="v"><el-button v-if="k==='attachment_name'&&detail[k]" link type="primary" @click="download(detail)">{{detail[k]}}</el-button><span v-else>{{k==='representative'?(detail[k]?'是':'否'):detail[k]??'—'}}</span></el-descriptions-item>
</template></el-descriptions>
<template v-if="detail.category"><h3>关联论文 · {{linked(detail).length}}</h3>
<p v-for="r in linked(detail)" :key="r.id"><button class="name" @click="detail=r">{{r.title}}</button>　{{r.publication_year}}</p></template>
<el-button v-else-if="parent(detail)" @click="detail=parent(detail)">查看项目 · {{parent(detail).title}}</el-button>
</template></el-dialog>
<el-dialog :model-value="!!form" destroy-on-close @close="form=null" :title="(edit?'编辑':'新增')+label" width="min(690px,95vw)">
<el-form v-if="form" label-position="top" class="research-form" @submit.prevent="save">
<el-form-item :label="label+'名称'" required><el-input v-model="form.title" :maxlength="projects?100:200"/></el-form-item>
<template v-if="projects">
<el-form-item label="项目编号" required><el-input v-model="form.id" :disabled="edit" maxlength="20"/></el-form-item>
<el-form-item label="项目类别"><el-select v-model="form.category"><el-option v-for="v in cats" :key="v" :value="v"/></el-select></el-form-item>
<el-form-item label="负责人"><el-select v-model="form.leader_id"><el-option v-for="u in db.leaders" :key="u.id" :value="u.id" :label="u.name"/></el-select></el-form-item>
<el-form-item v-for="k in ['start_date','end_date']" :key="k" :label="fields[k]" required><el-date-picker v-model="form[k]" value-format="YYYY-MM-DD"/></el-form-item>
<el-form-item label="预算（万元）"><el-input v-model="form.budget"/></el-form-item>
<el-form-item label="状态"><el-select v-model="form.status"><el-option v-for="v in states" :key="v" :value="v"/></el-select></el-form-item>
</template><template v-else>
<el-form-item v-for="k in ['authors','journal','doi']" :label="fields[k]" :key="k" :required="k!=='doi'"><el-input v-model="form[k]"/></el-form-item>
<el-form-item label="发表年份"><el-input-number v-model="form.publication_year" :min="1800" :max="db.year"/></el-form-item>
<el-form-item label="所属项目"><el-select v-model="form.project_id" clearable :value-on-clear="null" filterable><el-option v-for="p in db.projects" :key="p.id" :label="p.title" :value="p.id"/></el-select></el-form-item>
<el-checkbox v-model="form.representative">代表性成果</el-checkbox></template>
<el-form-item label="PDF 附件（可选，最多 5 MiB）"><input type="file" accept=".pdf" @change="file=$event.target.files[0]"/></el-form-item>
</el-form><template #footer><el-button @click="form=null">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存</el-button></template></el-dialog>
</template></section></template>
<style scoped>
.tools{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:18px}.tools .el-button{margin:0}.name{border:0;background:none;padding:0;color:#006957;text-align:left;font:inherit;font-weight:600;cursor:pointer}.sub{color:#657b76;font-size:12px}.research-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(235px,1fr));gap:0 18px}.panel{padding:20px}.panel h2{margin:0 0 18px}

.summaries{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;margin-bottom:18px}
.summaries button{--ink:#145576;--tint:#d8ecff;position:relative;text-align:left;padding:15px 20px;border-radius:16px;background:linear-gradient(115deg,#fff,var(--tint));border:1px solid #dfebed;box-shadow:0 4px 16px #1736560a;color:var(--ink);font-size:14px;cursor:pointer}
.summaries button:nth-child(2){--ink:#00775f;--tint:#cdf7e8}
.summaries button:nth-child(3){--ink:#6540bc;--tint:#e9e0ff}
.summaries button:nth-child(4){--ink:#a6500d;--tint:#ffead0}
.summaries button:nth-child(5){--ink:#85445b;--tint:#fae2ea}
.summaries button[aria-pressed=true],.summaries button:hover{border-color:var(--ink);box-shadow:inset 0 0 0 1px var(--ink)}
.summaries button strong{display:block;margin-top:5px;font:700 29px Arial}
.summaries button svg{position:absolute;width:38px;height:38px;padding:8px;right:16px;top:calc(50% - 19px);background:#ffffffbf;border-radius:12px}
.funds .tools{background:white;padding:14px 18px;border-radius:15px;box-shadow:0 4px 16px #1736560a}
.funds .tools .el-input{order:-2;flex:1}.funds .tools .el-select{order:-1}.funds .tools button:first-child{order:1}.funds .tools button:last-child{order:2}
.funds .panel{border:0;border-radius:17px;box-shadow:0 6px 22px #113a620b}
.funds :deep(.el-table th.el-table__cell){background:#ebf2fa;color:#374e69}
.funds :deep(.el-table){border-radius:10px;--el-table-border-color:#edf1f6;--el-table-row-hover-bg-color:#f3f9fc}
.funds .name{color:#163955;font-size:15px}.funds .name:hover{text-decoration:underline}
.tag,.papers{padding:4px 9px;border-radius:7px;font-size:13px;background:#e4edff;color:#345bbb;border:none}
.c0{background:#f2e8ff;color:#693db3}.c1{background:#dcf6f2;color:#096b60}.c3{background:#ffeed9;color:#99560a}
.phase{font-weight:600}.phase:before{content:'●';font-size:10px;margin-right:6px}.s0{color:#00785e}.s1{color:#6346aa}.s2{color:#b24c00}.s3{color:#875067}
.papers{cursor:pointer;background:#edf4ff;font-weight:600}.papers:hover{background:#dce9ff}
</style>

