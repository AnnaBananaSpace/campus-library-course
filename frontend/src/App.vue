<script setup>
import BookJacket from './BookJacket.vue'
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from './api'
import Services from './Services.vue'
import Research from './Research.vue'
import Circulation from './Circulation.vue'
import Dashboard from './Dashboard.vue'

const profile = ref(null), menus = ref([]), tab = ref(''), categories = ref([]), readers = ref([])
const dashboard = ref(null), items = ref([]), total = ref(0), busy = ref(false), saving = ref(false)
const error = ref(''), loginError = ref(''), loadingSession = ref(true)
const credentials = reactive({ username: '', password: '' })
const filters = reactive({ q: '', status: '', category: '', order: 'desc', page: 1, size: 12 })
const edit = ref(null), detail = ref(null), dialog = ref(''), uploadFile = ref()
const staff = computed(() => ['admin', 'librarian'].includes(profile.value?.role))
const descriptions = {
  desk:'按到期时间跟进借阅，提醒读者并查看已读状态。',
  shelf:'集中查看借阅期限、待取图书与想读清单。',
  requests:'读者提交需求，馆员回复采购计划。采纳后仍需实际入库。',
  projects:'按负责人管理图书馆研究课题，跟踪经费、期限与关联成果。',
  papers:'检索论文、标记代表作和归档 PDF 全文。',
  research:'查看项目进度、近五年发表趋势和最近十条操作。',
  circulation: '按单册追踪借还与维修，查看预约顺序和取书期限。',
  dashboard: '查看馆藏、借阅趋势和最近的业务操作。',
  books: '查询馆藏、查看可借册数与图书详情。',
  loans: '查询借阅记录、到期时间与归还状态。'
}
const statusName = { active: '在借', overdue: '逾期', returned: '已归还' }
const statusType = { active: 'primary', overdue: 'danger', returned: 'success' }
let refreshVersion = 0
const initial=ref(''), quick=ref(''), saved=ref([]), notice=ref(0), generation=ref(0)
const cards=ref(false), blocked=ref({})
function viewMode(value){
 cards.value=value
 sessionStorage.setItem('libraryView:'+profile.value.id,value?'cards':'rows')
}
function holdLabel(book){
 return book.archived?'已下架':blocked.value[book.id]||(book.available?'预约':'排队')
}
let serial=0, timer
async function syncServices(){
 if(!profile.value)return
 const n=++serial
 try{
  const v=await api('/services')
  if(n!==serial)return
  saved.value=(v.saved||[]).map(x=>x.id)
  blocked.value=Object.fromEntries([...(v.holds||[]).map(x=>[x.book_id,x.state==='ready'?'待取书':'已预约']),...v.loans.map(x=>[x.book_id,'在借'])])
  notice.value=v.loans.filter(x=>staff.value?x.remaining<=7&&!x.reminded:x.sent_at&&!x.seen_at).length
 }catch(e){if(n===serial)error.value=e.message}
}
async function collect(book){
 const remove=saved.value.includes(book.id)
 try{
  await api('/shelf/'+book.id,{method:remove?'DELETE':'PUT'})
  await syncServices()
  ElMessage.success(remove?'已移出想读清单':'已加入我的书房')
 }catch(e){ElMessage.error(e.message)}
}
function catalogue(x){
 showBook()
 Object.assign(edit.value,{title:x.title,author:x.author,isbn:x.isbn||''})
}
function locate(value){
 initial.value=value
 quick.value=''
 if(tab.value==='circulation')generation.value++
 else openTab('circulation',true)
}
async function find(){
 const q=quick.value.trim()
 if(!q)return
 if(/^C\d{6,}$/i.test(q))return locate(q.toUpperCase())
 if(tab.value!=='books')await openTab('books')
 Object.assign(filters,{q,status:'active',category:''})
 quick.value=''
 await filter()
}
function keyboard(e){
 if(profile.value&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!dialog.value&&!document.querySelector('.el-overlay:not([style*="display: none"])')){
  e.preventDefault()
  document.getElementById('quick-find')?.focus()
 }
}
onMounted(()=>{
 window.addEventListener('keydown',keyboard)
 timer=setInterval(()=>{if(!document.hidden)syncServices()},60000)
})
onUnmounted(()=>{window.removeEventListener('keydown',keyboard);clearInterval(timer)})

function logout() {
  serial++;saved.value=[];blocked.value={};notice.value=0;initial.value=quick.value="";dashboard.value=null;detail.value=null
  refreshVersion++
  busy.value = false
  sessionStorage.removeItem('libraryToken')
  profile.value = null
  tab.value = ''
  dialog.value = ''
  credentials.password = ''
}
async function beginSession() {
  const session = await api('/auth/me')
  const kinds = await api('/categories')
  profile.value = session.user
  const mode=sessionStorage.getItem('libraryView:'+profile.value.id)
  cards.value=mode?mode==='cards':!staff.value
  menus.value = session.menus
  categories.value = kinds.items
  syncServices()
  await openTab(menus.value.some(row => row.code === location.hash.slice(1)) ? location.hash.slice(1) : menus.value[0].code)
}
async function login() {
  if (!credentials.username.trim() || !credentials.password) { loginError.value = '请输入用户名和密码'; return }
  loginError.value = ''
  saving.value = true
  try {
    const result = await api('/auth/login', { method: 'POST', data: credentials })
    sessionStorage.setItem('libraryToken', result.token)
    await beginSession()
    credentials.password = ''
  } catch (err) { loginError.value = err.message }
  finally { saving.value = false }
}
function expire() { logout(); loginError.value = '登录已失效，请重新登录' }
onMounted(async () => {
  window.addEventListener('library-session-expired', expire)
  try { if (sessionStorage.getItem('libraryToken')) await beginSession() }
  catch (err) { logout(); loginError.value = err.message }
  finally { loadingSession.value = false }
})
onUnmounted(() => window.removeEventListener('library-session-expired', expire))
async function openTab(target,keep=false) {
  if(!keep)initial.value=''
  generation.value++
  if(target==='shelf'||target==='desk'||target==='dashboard'||target==='books')syncServices()
  if (target === tab.value) return refresh()
  tab.value = target
  history.replaceState(null, '', '#' + target)
  Object.assign(filters, { q: '', status: target === 'books' ? 'active' : '', category: '', order: 'desc', page: 1 })
  items.value = []
  total.value = 0
  await refresh()
}
async function refresh() {
  const version = ++refreshVersion
  const target = tab.value
  error.value = ''
  busy.value = true
  try {
    if (['shelf','requests','desk','projects','papers','research','circulation'].includes(target)) return
    if (target === 'dashboard') {
      const result = await api('/dashboard')
      if (version === refreshVersion) dashboard.value = result
    } else {
      const result = await api('/' + target, { params: filters })
      if (version === refreshVersion) {
        if (!result.items.length && result.total && filters.page > 1) {
          filters.page = Math.ceil(result.total / filters.size)
          return refresh()
        }
        items.value = result.items
        total.value = result.total
      }
    }
  } catch (err) { if (version === refreshVersion) error.value = err.message }
  finally { if (version === refreshVersion) busy.value = false }
}
function filter() { filters.page = 1; return refresh() }
function showBook(row) {
  edit.value = row ? { ...row, archived: !!row.archived } :
    { isbn: '', title: '', author: '', publisher: '', published_on: '', category_id: null, stock_total: 1, archived: false, summary: '' }
  uploadFile.value = null
  dialog.value = 'bookEdit'
}
async function showDetail(type, id) {
  try {
    detail.value = await api('/' + type + '/' + id)
    dialog.value = type === 'books' ? 'bookDetail' : 'loanDetail'
  } catch (err) { ElMessage.error(err.message) }
}
function selectFile(event) {
  const file = event.target.files[0]
  if (file && (!file.name.toLowerCase().endsWith('.pdf') || file.size > 5 * 1024 * 1024)) {
    event.target.value = ''
    uploadFile.value = null
    ElMessage.error('请选择不超过 5 MiB 的 PDF')
  } else uploadFile.value = file
}
function validIsbn(raw) {
  const text = raw.trim().toUpperCase()
  if (!/^[0-9]+(?:-[0-9]+)*-?X?$/.test(text) || text.endsWith('-')) return false
  const isbn = text.replaceAll('-', '')
  const digits = [...isbn].map(c => c === 'X' ? 10 : Number(c))
  if (/^[0-9]{9}[0-9X]$/.test(isbn)) {
    return isbn !== '0000000000' && digits.reduce((sum, n, i) => sum + n * (10 - i), 0) % 11 === 0
  }
  return /^97[89][0-9]{10}$/.test(isbn) &&
    digits.reduce((sum, n, i) => sum + n * (i % 2 ? 3 : 1), 0) % 10 === 0
}
async function submitBook() {
  const value = edit.value
  if (![value.isbn, value.title, value.author, value.publisher, value.published_on, value.category_id, value.stock_total].every(x => String(x || '').trim())) {
    ElMessage.error('请填写全部必填字段')
    return
  }
  if (!validIsbn(value.isbn)) {
    ElMessage.error('ISBN 格式或校验位错误，请核对书号')
    return
  }
  saving.value = true
  let saved = false
  try {
    const result = await api(value.id ? '/books/' + value.id : '/books', { method: value.id ? 'PUT' : 'POST', data: value })
    edit.value.id = result.id
    if(tab.value==="requests")generation.value++
    saved = true
    if (uploadFile.value) await api('/books/' + result.id + '/attachment', { method: 'POST', file: uploadFile.value })
    dialog.value = ''
    ElMessage.success('图书已保存')
  } catch (err) { ElMessage.error(saved ? '书目已保存，附件未更新。' + err.message : err.message) }
  finally { saving.value = false; await refresh() }
}
async function attachment(book) {
  try {
    const blob = await api('/books/' + book.id + '/attachment', { download: true })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = book.attachment_name
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (err) { ElMessage.error(err.message) }
}
function futureDate() {
  const today = new Date()
  today.setDate(today.getDate() + 30)
  return [today.getFullYear(), String(today.getMonth() + 1).padStart(2, '0'), String(today.getDate()).padStart(2, '0')].join('-')
}
const bookOptions = ref([])
let bookSearchVersion = 0
async function searchBooks(query = '') {
  const version = ++bookSearchVersion
  try {
    const result = await api('/books', { params: { q: query, status: 'active', size: 50 } })
    if (version === bookSearchVersion) bookOptions.value = result.items
  } catch (err) { ElMessage.error(err.message) }
}
async function showLoan(row) {
  try {
    if (!row) {
      const [result] = await Promise.all([api('/readers'), searchBooks()])
      readers.value = result.items
    }
    edit.value = row ? { ...row } : { book_id: null, reader_id: null, due_on: futureDate(), note: '' }
    dialog.value = 'loanEdit'
  } catch (err) { ElMessage.error(err.message) }
}
async function submitLoan() {
  const value = edit.value
  if (!value.due_on || (!value.id && (!value.book_id || !value.reader_id))) {
    ElMessage.error('请选择图书、读者并填写到期日期')
    return
  }
  const data = value.id ? { note: value.note, ...(value.returned_on ? {} : { due_on: value.due_on }) } : value
  saving.value = true
  try {
    await api(value.id ? '/loans/' + value.id : '/loans', { method: value.id ? 'PATCH' : 'POST', data })
    dialog.value = ''
    ElMessage.success(value.id ? '借阅已更新' : '借阅已登记')
    await refresh()
  } catch (err) { ElMessage.error(err.message) }
  finally { saving.value = false }
}
async function confirmAction(message, path, method, data) {
  try { await ElMessageBox.confirm(message, '确认操作', { confirmButtonText: '确认', cancelButtonText: '取消' }) }
  catch { return }
  try { const r=await api(path, { method, data }); ElMessage.success(r.state==='ready'?'已留书，48 小时内取书':r.state==='waiting'?'已加入排队':'操作已完成'); await refresh();syncServices() }
  catch (err) { ElMessage.error(err.message) }
}
const dialogTitles = { bookEdit: '图书信息', loanEdit: '借阅登记', bookDetail: '图书详情', loanDetail: '借阅详情' }
</script>

<template>
  <div v-if="loadingSession" class="loading-screen">正在进入图书馆</div>
  <div v-else-if="!profile" class="login-layout">
    <div class="login-art">
      <span class="library-symbol" aria-hidden="true"><svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 5c5-1 8 0 11 3 3-3 6-4 11-3v16c-5-1-8 0-11 3-3-3-6-4-11-3V5Zm11 3v16"/></svg></span>
      <p>校园图书馆</p><h1>馆藏与借阅<br>管理系统</h1>
      <div class="library-lines" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
    </div>
    <main class="login-main">
      <form @submit.prevent="login">
        <h2>登录系统</h2><p>使用馆员或读者账号访问。</p>
        <label for="username">用户名</label><el-input id="username" v-model="credentials.username" autocomplete="username" placeholder="请输入用户名" maxlength="40" />
        <label for="password">密码</label><el-input id="password" v-model="credentials.password" type="password" show-password autocomplete="current-password" placeholder="请输入密码" maxlength="128" />
        <p v-if="loginError" class="form-error" role="alert">{{ loginError }}</p>
        <el-button type="primary" native-type="submit" size="large" :loading="saving">登录</el-button>
      </form>
    </main>
  </div>
  <div v-else class="layout">
    <aside class="sidebar">
      <div class="brand"><span class="library-symbol" aria-hidden="true"><svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 5c5-1 8 0 11 3 3-3 6-4 11-3v16c-5-1-8 0-11 3-3-3-6-4-11-3V5Zm11 3v16"/></svg></span><div><strong>校园图书馆</strong><span>馆藏与借阅管理</span></div></div>
      <nav aria-label="业务导航">
        <button v-for="menu in menus" :key="menu.code" :class="{ selected: tab === menu.code }"
          :aria-current="tab === menu.code ? 'page' : undefined" @click="openTab(menu.code)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path v-if="menu.code === 'dashboard'" d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"/>
            <path v-else-if="menu.code === 'books'" d="M5 4h13v16H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2m-2 13a2 2 0 0 1 2-2h12M8 8h6"/>
            <path v-else-if="menu.code==='desk'" d="M4 17h16l-2-3V9a6 6 0 0 0-12 0v5zM10 20h4"/>
            <path v-else-if="menu.code==='shelf'" d="M4 3h6v18H4zM12 5l5-1 4 15-5 1z"/>
            <path v-else-if="menu.code==='requests'" d="M5 3h14v18l-7-4-7 4zM9 9h6m-3-3v6"/>
            <path v-else-if="menu.code==='projects'" d="M3 6h7l2 2h9v12H3zM3 10h18"/>
            <path v-else-if="menu.code==='papers'" d="M5 3h10l4 4v14H5zM9 11h6M9 15h6"/>
            <path v-else-if="menu.code==='research'" d="M3 3v18h18M8 16v-5m5 5V5m5 11V8"/>
            <path v-else-if="menu.code === 'circulation'" d="M3 7h17l-4-4M21 17H4l4 4M5 11v2m4-2v2m5-2v2m5-2v2"/>
            <path v-else d="M5 5h14v14H5zM8 9h8m-8 4h8m-8 3h4"/>
          </svg>
          <span v-if="menu.code===(staff?'desk':'shelf')&&notice" class="num" aria-hidden="true">{{notice}}</span>
          {{ menu.code === 'loans' && !staff ? '我的借阅' : menu.label }}
        </button>
      </nav>
      <div class="session"><span class="avatar">{{ profile.display_name.slice(0,1) }}</span><div><strong>{{ profile.display_name }}</strong><span>{{ profile.role_label }}</span></div><button @click="logout" title="退出登录" aria-label="退出登录">退出</button></div>
    </aside>
    <main class="workspace" :class="{overview:tab==='dashboard',libraryView:tab==='books'}">
      <div class="quickbar">
        <form @submit.prevent="find"><input id="quick-find" aria-label="全馆快搜" v-model="quick" placeholder="书名、作者、ISBN 或单册号" maxlength="160"><kbd v-if="!quick">Ctrl K</kbd><button>快搜</button></form>
        <button class="notice" @click="openTab(staff?'desk':'shelf')">{{staff?'待提醒':'未读提醒'}} <b>{{notice}}</b></button>
      </div>
      <header class="page-header">
        <svg v-if="tab==='books'" class="shelves" viewBox="0 0 380 110" aria-hidden="true">
          <g v-for="(h,i) in [52,66,79,64,91,72,57,84,75,64,89,74,52,67,82,70]" :key="i" :transform="'translate('+(16+i*22)+' '+(100-h)+') skewX('+(i%5===2?-10:0)+')'">
            <rect width="19" :height="h" rx="3" :fill="['#79e8cb','#8f95fa','#ffe3ac','#56bfd6','#edfaff'][i%5]"/>
            <path d="M4 7H15M4 10H15M9 17V36" stroke="#133963" opacity=".62" stroke-width="2"/>
            <circle cx="9" :cy="h-8" r="3" fill="#21497a"/>
          </g>
          <path d="M0 102H380" stroke="#bbfdee" stroke-width="3"/>
        </svg>
        <svg v-if="tab==='dashboard'" class="folio" viewBox="0 0 470 170" fill="none" aria-hidden="true">
          <defs><linearGradient id="pages"><stop stop-color="#70ffda"/><stop offset=".48" stop-color="#fcffed"/><stop offset="1" stop-color="#afadff"/></linearGradient></defs>
          <g stroke="url(#pages)" stroke-width="1.2">
            <path v-for="n in 24" :key="n" :d="'M230 139 Q160 '+(120-n*4)+' '+(38+n*3)+' '+(123-n*4)+' Q175 '+(135-n*4.8)+' 230 139 Q280 '+(130-n*5)+' '+(425-n*3)+' '+(123-n*4)+' Q310 '+(115-n*4)+' 230 139'" :opacity=".19+n*.026"/>
          </g>
          <g fill="#fff5bf"><path v-for="n in 19" :key="n" d="M0 -5 Q0 0 4 0 Q0 0 0 5 Q0 0 -4 0 Q0 0 0 -5" :transform="'translate('+(60+n*83%340)+' '+(14+n*31%80)+') scale('+(n%4*.28+.35)+')'"/></g>
        </svg>
        <div><h1>{{ tab === 'loans' && !staff ? '我的借阅' : menus.find(x => x.code === tab)?.label }}</h1><p>{{ descriptions[tab] }}</p>
        <div v-if="tab==='dashboard'" class="shortcuts" ><button @click="showLoan()">＋ 登记借出</button><button @click="openTab('desk')">到期跟进 →</button><button @click="openTab('requests')">处理荐购 →</button><button @click="openTab('circulation')">单册借还 →</button></div></div>
        <el-button v-if="tab==='dashboard'" @click="refresh" :loading="busy">刷新数据</el-button>
        <el-button v-if="tab==='books' && staff" type="primary" @click="showBook()">＋ 新增图书</el-button>
        <el-button v-if="tab==='loans' && staff" type="primary" @click="showLoan()">＋ 登记借阅</el-button>
      </header>
      <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon class="page-error" />
      <div v-if="tab==='dashboard'" v-loading="busy">

        <Dashboard v-if="dashboard" :data="dashboard" />
      </div>
      <Services v-else-if="['shelf','desk','requests'].includes(tab)" :key="tab+generation" :page="tab" :staff="staff" @detail="id=>showDetail('books',id)" @catalogue="catalogue" @route="openTab" @updated="syncServices"/>
      <Research v-else-if="['projects','papers','research'].includes(tab)" :key="tab" :page="tab" />
      <Circulation :initial="initial" :key="generation" v-else-if="tab==='circulation'" :staff="staff" />
      <section v-else class="panel listing">
        <el-form class="filters" inline @submit.prevent="filter">
          <el-input v-model="filters.q" clearable :placeholder="tab==='books' ? '搜索书名、作者或 ISBN' : '搜索书名、ISBN 或读者'" aria-label="关键词" @clear="filter" />
          <el-select v-model="filters.category" aria-label="按分类筛选" placeholder="全部分类" @change="filter">
            <el-option label="全部分类" value="" /><el-option v-for="row in categories" :key="row.id" :value="String(row.id)" :label="row.name" />
          </el-select>
          <el-select v-model="filters.status" aria-label="按状态筛选" placeholder="全部状态" @change="filter">
            <el-option label="全部状态" value="" />
            <template v-if="tab==='books'"><el-option label="在架" value="active" /><el-option label="下架" value="archived" /></template>
            <template v-else><el-option v-for="(label,value) in statusName" :key="value" :label="label" :value="value" /></template>
          </el-select>
          <el-select v-model="filters.order" aria-label="按日期排序" @change="filter">
            <el-option label="日期从新到旧" value="desc" /><el-option label="日期从旧到新" value="asc" />
          </el-select>
          <div style="display:flex;gap:4px"><el-button native-type="submit">查询</el-button><el-button @click="Object.assign(filters,{q:'',category:'',status:tab==='books'?'active':'',order:'desc'});filter()">重置</el-button></div>
        </el-form>
        <div class="catalog-switch" v-if="tab==='books'">
          <span>共 <b>{{total}}</b> 种书目</span>
          <el-button-group><el-button :type="cards?'primary':'default'" @click="viewMode(true)">卡片</el-button><el-button :type="!cards?'primary':'default'" @click="viewMode(false)">表格</el-button></el-button-group>
        </div>
        <div v-if="tab==='books'&&cards" class="catalog-grid" v-loading="busy">
          <el-empty v-if="!items.length&&!busy" description="未找到书目，试试其他关键词或重置筛选"/>
          <article v-for="book in items" :key="book.id" class="catalog-card">
            <div class="book-body">
              <BookJacket :book="book"/>
              <div class="book-info">
                <button class="book-link" @click="showDetail('books',book.id)">{{book.title}}</button>
                <p>{{book.author}}</p><p>{{book.publisher}}</p>
                <small>{{book.isbn}}</small>
              </div>
            </div>
            <div class="catalog-actions"><span :class="{none:!book.available||book.archived}">{{book.archived?'已下架':book.available?'可借 '+book.available+' 册':'暂无空闲'}}</span>
              <template v-if="staff"><el-button link @click="showBook(book)">编辑</el-button><el-button type="primary" plain @click="locate(book.isbn)">单册</el-button></template>
              <template v-else><el-button link :disabled="!!book.archived&&!saved.includes(book.id)" @click="collect(book)">{{saved.includes(book.id)?'移出想读':'＋ 想读'}}</el-button>
              <el-button type="primary" plain :disabled="!!book.archived||!!blocked[book.id]" @click="confirmAction('预约《'+book.title+'》？','/holds','POST',{book_id:book.id})">{{holdLabel(book)}}</el-button></template>
            </div>
          </article>
        </div>
        <el-table v-else :key="tab"  :data="items" v-loading="busy" empty-text="没有符合条件的记录" row-key="id">
          <el-table-column label="书名 / ISBN" :min-width="tab==='books'?242:190"><template #default="{row}"><div class="titleCell"><div v-if="tab==='books'" class="miniBook"><BookJacket :book="row"/></div><div><button class="book-link" @click="showDetail(tab,row.id)">{{row.title}}</button><span class="isbn">{{row.isbn}}</span></div></div></template></el-table-column>
          <el-table-column prop="category" label="分类" min-width="99"><template #default="{row}"><span :class="'genre tone-'+row.category_id%5">{{row.category}}</span></template></el-table-column>
          <template v-if="tab==='books'">
            <el-table-column prop="author" label="作者" min-width="110" show-overflow-tooltip />
            <el-table-column prop="published_on" label="出版日期" min-width="108" />
            <el-table-column label="可借 / 馆藏" min-width="105"><template #default="{row}">{{row.archived ? '—' : row.available}} / {{row.stock_total}}<div class="capacity" v-if="!row.archived"><i :style="{width:100*row.available/(row.stock_total||1)+'%'}"></i></div></template></el-table-column>
            <el-table-column label="状态" width="83"><template #default="{row}"><el-tag :type="row.archived ? 'info' : 'success'" effect="light">{{ row.archived ? '下架' : '在架' }}</el-tag></template></el-table-column>
          </template>
          <template v-else>
            <el-table-column prop="reader" label="读者" min-width="95" />
            <el-table-column prop="borrowed_on" label="借出日期" min-width="108" />
            <el-table-column prop="due_on" label="到期日期" min-width="108" />
            <el-table-column label="状态" width="88"><template #default="{row}"><el-tag :type="statusType[row.status]">{{statusName[row.status]}}</el-tag></template></el-table-column>
          </template>
          <el-table-column v-if="!staff&&tab==='books'" label="操作" width="146" fixed="right"><template #default="{row}">
            <el-button link type="primary" :disabled="!!row.archived&&!saved.includes(row.id)" @click="collect(row)">{{saved.includes(row.id)?'移出想读':'＋ 想读'}}</el-button>
            <el-button link :disabled="!!row.archived||!!blocked[row.id]" @click="confirmAction('预约《'+row.title+'》？','/holds','POST',{book_id:row.id})">{{holdLabel(row)}}</el-button>
          </template></el-table-column>
          <el-table-column v-if="staff" fixed="right" label="操作" :width="tab==='books' ? 178 : 158"><template #default="{row}">
            <template v-if="tab==='books'"><el-button text type="primary" @click="locate(row.isbn)">单册</el-button><el-button text type="primary" @click="showBook(row)">编辑</el-button><el-button text type="danger" @click="confirmAction('删除这条图书记录？','/books/'+row.id,'DELETE')">删除</el-button></template>
            <template v-else>
              <el-button text type="primary" @click="showLoan(row)">编辑</el-button>
              <el-button v-if="!row.returned_on" text type="primary" @click="confirmAction('确认办理归还？','/loans/'+row.id,'PATCH',{return_book:true})">归还</el-button>
              <el-button v-else-if="profile.role==='admin'" text type="danger" @click="confirmAction('删除这条已归还的借阅记录？','/loans/'+row.id,'DELETE')">删除</el-button>
            </template>
          </template></el-table-column>
        </el-table>
        <footer class="list-footer"><span>{{total}} 条记录</span><el-pagination v-model:current-page="filters.page" :page-size="filters.size" :total="total" layout="prev,pager,next" @current-change="refresh" /></footer>
      </section>
    </main>
    <el-dialog :model-value="!!dialog" :title="dialogTitles[dialog]" width="min(720px, 94vw)" :close-on-click-modal="false" @close="dialog=''">
      <el-form v-if="dialog==='bookEdit'" class="edit-grid" label-position="top" @submit.prevent="submitBook">
        <el-form-item label="书名" required><el-input v-model="edit.title" maxlength="160" /></el-form-item>
        <el-form-item label="ISBN" required><el-input v-model="edit.isbn" aria-label="ISBN" placeholder="ISBN-10 或 ISBN-13" maxlength="20" /></el-form-item>
        <el-form-item label="作者" required><el-input v-model="edit.author" maxlength="120" /></el-form-item>
        <el-form-item label="出版社" required><el-input v-model="edit.publisher" maxlength="120" /></el-form-item>
        <el-form-item label="出版日期" required><el-date-picker v-model="edit.published_on" value-format="YYYY-MM-DD" type="date" /></el-form-item>
        <el-form-item label="分类" required><el-select v-model="edit.category_id"><el-option v-for="row in categories" :key="row.id" :value="row.id" :label="row.name" /></el-select></el-form-item>
        <el-form-item label="馆藏册数" required><el-input-number v-model="edit.stock_total" :min="1" :max="9999" /></el-form-item>
        <el-form-item label="下架"><el-switch v-model="edit.archived" /></el-form-item>
        <el-form-item label="简介" class="wide"><el-input v-model="edit.summary" type="textarea" maxlength="1000" /></el-form-item>
        <el-form-item label="PDF 附件（最多 5 MiB）" class="wide"><input type="file" accept=".pdf,application/pdf" @change="selectFile" /><small v-if="edit.attachment_name">当前附件 {{edit.attachment_name}}</small></el-form-item>
        <div class="wide form-actions"><el-button @click="dialog=''">取消</el-button><el-button native-type="submit" type="primary" :loading="saving">保存</el-button></div>
      </el-form>
      <el-form v-else-if="dialog==='loanEdit'" class="edit-grid" label-position="top" @submit.prevent="submitLoan">
        <el-form-item v-if="!edit.id" label="图书" required><el-select v-model="edit.book_id" filterable remote :remote-method="searchBooks"><el-option v-for="row in bookOptions" :key="row.id" :value="row.id" :label="row.title+' · 可借 '+row.available" :disabled="!row.available" /></el-select></el-form-item>
        <el-form-item v-if="!edit.id" label="读者" required><el-select v-model="edit.reader_id" filterable><el-option v-for="row in readers" :key="row.id" :value="row.id" :label="row.display_name+' · '+row.username" /></el-select></el-form-item>
        <el-form-item label="到期日期" required><el-date-picker v-model="edit.due_on" value-format="YYYY-MM-DD" type="date" :disabled="!!edit.returned_on" /></el-form-item>
        <el-form-item label="备注" class="wide"><el-input v-model="edit.note" type="textarea" maxlength="250" /></el-form-item>
        <div class="wide form-actions"><el-button @click="dialog=''">取消</el-button><el-button native-type="submit" type="primary" :loading="saving">保存</el-button></div>
      </el-form>
      <template v-else-if="dialog==='bookDetail'">
        <h2>{{detail.book.title}}</h2>
        <dl class="detail-list"><template v-for="(label,key) in {id:'图书编号',isbn:'ISBN',author:'作者',publisher:'出版社',published_on:'出版日期',category:'分类',owner:'责任人',stock_total:'馆藏册数',available:'库存余量',created_at:'登记时间',summary:'简介'}" :key="key"><dt>{{label}}</dt><dd>{{detail.book[key] ?? '—'}}</dd></template><dt>状态</dt><dd>{{detail.book.archived ? '已下架' : '在架'}}</dd><dt>附件</dt><dd><el-button v-if="detail.book.attachment_name" link type="primary" @click="attachment(detail.book)">{{detail.book.attachment_name}}</el-button><span v-else>—</span></dd></dl>
        <h3>关联借阅记录</h3><el-table :data="detail.loans" empty-text="暂无借阅记录" max-height="230"><el-table-column prop="reader" label="读者" /><el-table-column prop="borrowed_on" label="借出日期" /><el-table-column prop="due_on" label="到期日期" /><el-table-column label="状态"><template #default="{row}">{{statusName[row.status]}}</template></el-table-column></el-table>
      </template>
      <template v-else-if="dialog==='loanDetail'"><h2>{{detail.title}}</h2><dl class="detail-list"><template v-for="(label,key) in {id:'借阅编号',copy_id:'单册编号',book_id:'图书编号',isbn:'ISBN',category:'分类',reader:'读者',operator:'登记馆员',borrowed_on:'借出日期',due_on:'到期日期',returned_on:'归还日期',note:'备注'}" :key="key"><dt>{{label}}</dt><dd>{{detail[key] || '—'}}</dd></template><dt>状态</dt><dd>{{statusName[detail.status]}}</dd></dl></template>
    </el-dialog>
  </div>
</template>
