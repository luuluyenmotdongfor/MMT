// Optional Node check using DOM stubs; does not validate a real browser or layout.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const root=require('path').resolve(__dirname,'..');
function surface(name){
 const html=fs.readFileSync(`${root}/dashboard/${name}.html`,'utf8');
 const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);assert.equal(new Set(ids).size,ids.length);
 const nodes=Object.fromEntries(ids.map(id=>['#'+id,{innerHTML:'',textContent:'',hidden:false,value:'',className:'',style:{setProperty(){}},classList:{toggle(){}},addEventListener(){},setAttribute(){},removeAttribute(){},showModal(){},close(){},reset(){}}]));
 const context=vm.createContext({document:{querySelector:s=>{assert(nodes[s],`missing HTML ID ${s}`);return nodes[s]},querySelectorAll:()=>[],addEventListener(){}},setInterval(){},setTimeout(){},clearTimeout(){},fetch:()=>new Promise(()=>{}),AbortSignal,Date,console,crypto:require('crypto').webcrypto});
 const scripts=[...html.matchAll(/<script defer src="\/assets\/([^"/]+)"/g)].map(m=>m[1]);
 for(const script of scripts)vm.runInContext(fs.readFileSync(`${root}/dashboard/${script}`,'utf8'),context);
 return {context,nodes};
}
(async()=>{
 const {context,nodes}=surface('parent');
 const app={app_id:'a'.repeat(64),device_id:'123',name:'<img src=x onerror=alert(1)>',exe_path:'<script>bad</script>',device_name:'Fixture',used_seconds:30,week_seconds:600,protected_reason:'',rule:{label:'<img src=x>',category:'game',enabled:true,blocked:false,daily_minutes:30,schedule:{enabled:true,windows:[{days:[5],start:1320,end:60}]}}};
 context.fixture={day:'2026-11-03',devices:[{id:'123',name:'<img src=x>',measurement_mode:'windows',used_seconds:70,daily_seconds:60,bonus_seconds:0,online:true,activity_state:'active',lock_on_limit:1,control_ready:true,control_status:'Sẵn sàng',schedule_policy:{enabled:false}}],requests:[],week:[{day:'2026-11-03',windows_seconds:70,demo_seconds:0}],applications:[app,{...app,app_id:'b'.repeat(64),used_seconds:20,week_seconds:300,rule:{...app.rule,category:'study'},protected_reason:'Protected fixture'}],commands:[{id:'456',name:'<script>bad</script>',status:'warning',detail:'<b>unsafe</b>',created:1}]};
 for(const page of ['overview','apps','web','controls','requests','reports','family','audit']){
  vm.runInContext(`overview=fixture;page='${page}';render()`,context);
  const html=nodes['#view'].innerHTML;
  assert(!html.includes('<script>bad'));assert(!html.includes('<img src=x'));
  if(page==='controls'){assert(html.includes('data-cancel-lock="456"'));assert(html.includes('data-lock="123"'));assert(html.includes('&lt;b&gt;unsafe'));}
  if(page==='web'){assert(html.includes('data-web-device="123"'));assert(html.includes('DNS'));}
  if(page==='family'){assert(html.includes('data-family="123"'));assert(html.includes('data-preset="9-11"'));}
  if(page==='apps'){assert(html.includes('data-app-rule="'+app.app_id+'"'));assert(html.includes('Protected fixture'));assert(html.includes('SHA-256'));assert(!html.includes('&lt;script&gt;bad'),'NT2: executable path must not be rendered');}
  if(page==='reports'){assert(html.includes('67%'));assert(html.includes('33%'));assert(html.includes('Ứng dụng trong 7 ngày'));}
 }
 const family=vm.runInContext('renderFamily({devices:[],children:[{id:"unpaired",name:"Con <nhỏ>"}]})',context);
 assert(family.includes('data-erase="unpaired"'));assert(family.includes('Con &lt;nhỏ&gt;'));
 const familySelect=fs.readFileSync(root+'/dashboard/parent.html','utf8').match(/<select id="family-age">([\s\S]*?)<\/select>/)[1];
 for(const age of ['6','7-11','12-17','6-8','9-11','12-14'])assert(familySelect.includes('<option value="'+age+'">'));
 context.fixture.requests=[{id:'request-id',device_id:'123',kind:'app',app_id:app.app_id,minutes:10,name:'<img src=x>',day:'2026-11-03',reason:'<script>bad</script>',status:'pending'}];
 vm.runInContext("overview=fixture;page='requests';render()",context);assert(nodes['#view'].innerHTML.includes('Xin mở'));assert(!nodes['#view'].innerHTML.includes('<img src=x'));
 vm.runInContext("auditData={items:[{id:1,action:'family_policy',name:'<img src=x>',detail:'<script>bad</script>',at:1}],total:25,offset:0,limit:20};page='audit';render()",context);assert(!nodes['#view'].innerHTML.includes('<script>bad'));assert(nodes['#view'].innerHTML.includes('25 sự kiện'));
 const row=(days,start,end,full=false)=>({querySelectorAll:()=>days.map(day=>({dataset:{day:String(day)}})),querySelector:selector=>selector==='[data-all-day]'?{checked:full}:{value:selector==='[data-start]'?start:end}});
 context.container={querySelectorAll:()=>[row([5],'22:00','01:00'),row([0],'18:00','00:00'),row([6],'00:00','00:00',true)]};
 const schedule=JSON.parse(vm.runInContext('JSON.stringify(readSchedule(container,true))',context));
 assert.deepEqual(schedule,{enabled:true,windows:[{days:[5],start:1320,end:60},{days:[0],start:1080,end:1440},{days:[6],start:0,end:1440}]});
 context.container={querySelectorAll:()=>[row([],'06:00','21:00')]};assert.throws(()=>vm.runInContext('readSchedule(container,true)',context));
 context.container={querySelectorAll:()=>[]};assert.throws(()=>vm.runInContext('readSchedule(container,true)',context));
 await vm.runInContext(`sessionInfo={role:"child-view"}; api=async route=>{
   if(route==="/api/child/audit")return {items:[]};
   return {today_seconds:route.endsWith("demo")?60:120, week:[], top_apps:[], top_domains:[], blocked_count:0};
 };showChildReport("windows")`,context);
 assert(nodes['#view'].innerHTML.includes('Em đã dùng 2 phút'));
 await vm.runInContext('showChildReport("demo")',context);
 assert(nodes['#view'].innerHTML.includes('Em đã dùng 1 phút'));
 const child=surface('child');child.context.fixture={paired:true,csrf:'fixture',measurement_mode:'windows',online:true,name:'Fixture',day:'2026-11-03',remaining_seconds:10,limit_seconds:60,used_seconds:50,bonus_seconds:0,activity_state:'active',active:true,idle_seconds:0,idle_threshold:60,requests:[],activity_events:[],lock_on_limit:true,control:{status:'Đang nhắc',countdown:15,reason:'app'},control_history:[{kind:'app',status:'closed',detail:'<b>escape</b>',updated:1}],schedule_policy:{enabled:false},applications:{items:[{...app,restriction:'<b>rule</b>'}],error:'',foreground:'fixture.exe'}};
 await vm.runInContext('loading=false;api=async()=>fixture;refreshChild()',child.context);
 assert(child.nodes['#timer-toggle'].hidden);assert(!child.nodes['#control-card'].hidden);assert(!child.nodes['#child-apps-card'].hidden);
 assert(child.nodes['#control-countdown'].textContent.includes('15 giây trước khi đóng ứng dụng'));
 assert(child.nodes['#control-history'].innerHTML.includes('&lt;b&gt;escape'));
 assert(child.nodes['#child-app-list'].innerHTML.includes('&lt;b&gt;rule'));
 assert(!child.nodes['#child-app-list'].innerHTML.includes('<img src=x'));
 assert.equal(child.nodes['#sync-error'].textContent,'');
 console.log('PASS all parent/child pages render, script order, HTML IDs, escaping, app-report groups and schedule editor with DOM stubs (not browser/layout tests).');
})().catch(e=>{console.error(e);process.exit(1)});
