/* RIPLEY ADS LAB10 · interfaz sin dependencias CDN.
   Todos los datos operativos y gráficos se solicitan a la base de datos. */
'use strict';
const $=q=>document.querySelector(q), $$=q=>Array.from(document.querySelectorAll(q));
const esc=s=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const str=s=>String(s??'');
const nfmt=n=>Number(n||0).toLocaleString('es-PE');
const COLORS=['#6d40b8','#b79be8','#56b5ba','#e4ad66','#4c78bc','#9d6cc5','#8ec0a9','#de8497'];
const catalogos={
 clientes:{title:'Clientes',pk:'cliente_id',columns:['cliente_id','nombre','email','telefono','fecha_registro'],fields:[
  ['nombre','Nombre completo','text',true],['email','Correo electrónico','email',true],['telefono','Teléfono','text',false],['fecha_registro','Fecha de registro','date',true]]},
 productos:{title:'Productos',pk:'sku',columns:['sku','nombre','marca','modelo','categoria','peso_kg','volumen_m3'],fields:[
  ['sku','SKU','text',true],['nombre','Nombre del producto','text',true],['marca','Marca','text',true],['modelo','Modelo','text',true],['categoria','Categoría','text',true],['peso_kg','Peso (kg)','number',true],['volumen_m3','Volumen (m³)','number',true]]},
 vehiculos:{title:'Vehículos',pk:'vehiculo_id',columns:['vehiculo_id','placa','tipo','capacidad_kg','capacidad_m3','disponible'],fields:[
  ['placa','Placa','text',true],['tipo','Tipo de vehículo','text',true],['capacidad_kg','Capacidad (kg)','number',true],['capacidad_m3','Volumen máximo (m³)','number',true],['disponible','Disponible','bool',true]]},
 empleados:{title:'Personal',pk:'empleado_id',columns:['empleado_id','nombre','rol','turno','activo'],fields:[
  ['nombre','Nombre completo','text',true],['rol','Rol','roles',true],['turno','Turno','text',false],['activo','Activo','bool',true]]}
};
const consultas={
 pedidos:{title:'Pedidos',filters:['estado',['EN_PACKING','PACKING_BLOQUEADO','VALIDADO','RUTA_ASIGNADA','EN_RUTA','EN_DOMICILIO','ENTREGADO','NO_CONCRETADO']]},
 packing:{title:'Unidades de packing',filters:['estado',['VALIDADA','PENDIENTE','BLOQUEADA']]},
 incidencias:{title:'Incidencias de packing',filters:['estado',['PENDIENTE','RESUELTA']]},
 rutas:{title:'Rutas',filters:['estado',['PLANIFICADA','EN_CURSO','FINALIZADA']]},
 entregas:{title:'Entregas',filters:['resultado',['EXITOSA','FALLIDA']]},
 notificaciones:{title:'Notificaciones',filters:['estado',['ENVIADA','EN_APP','FALLIDA']]}
};
const actividades={
 packing:{title:'Validación inteligente en packing',desc:'Comprobación de SKU, número de serie, incidencias y cierre del pedido.',ops:{
  packing_validar:{title:'Escanear y validar unidad',fields:[['unidad_id','ID de unidad','number','1'],['operario_id','ID del operario','number','1'],['sku','SKU leído','text',''],['serie','Serie leída','text','']]},
  packing_resolver:{title:'Resolver incidencia con supervisor',fields:[['incidencia_id','ID de incidencia','number','1'],['supervisor_id','ID del supervisor','number','6'],['confirmacion','Verificación visual realizada','check',true]]},
  packing_cerrar:{title:'Completar packing validado',fields:[['pedido_id','ID de pedido','number','1'],['operario_id','ID del operario','number','1']]}}},
 ruteo:{title:'Planificación y distribución de rutas',desc:'Asignación con control de capacidad de vehículos y conductores.',ops:{
  ruta_asignar:{title:'Asignar una ruta a pedidos',fields:[['vehiculo_id','ID del vehículo','number','11'],['conductor_id','ID del conductor','number','11'],['operador_id','ID del operador logístico','number','8'],['pedidos','Pedidos (IDs separados por comas)','text','13'],['distancia_km','Distancia (km)','number','25'],['duracion_min','Duración estimada (min)','number','70']]},
  ruta_iniciar:{title:'Iniciar recorrido',fields:[['ruta_id','ID de ruta','number','1'],['conductor_id','ID del conductor','number','11']]}}},
 entrega:{title:'Seguimiento y comunicación de entregas',desc:'Posicionamiento GPS, ETA, proximidad, estados y confirmación.',ops:{
  entrega_gps:{title:'Registrar ubicación GPS',fields:[['ruta_id','ID de ruta','number','1'],['latitud','Latitud','number','-12.1000'],['longitud','Longitud','number','-77.0300'],['velocidad_kmh','Velocidad (km/h)','number','20']]},
  entrega_eta:{title:'Recalcular pronóstico de llegada',fields:[['pedido_id','ID de pedido','number','13'],['gps_id','ID GPS','number','1'],['minutos','Minutos de llegada','number','30']]},
  entrega_proximidad:{title:'Detectar proximidad y notificar',fields:[['pedido_id','ID de pedido','number','13'],['gps_id','ID GPS','number','1'],['radio_m','Radio de alerta (metros)','number','500']]},
  entrega_domicilio:{title:'Confirmar llegada al domicilio',fields:[['pedido_id','ID de pedido','number','13'],['conductor_id','ID del conductor','number','11']]},
  entrega_confirmar:{title:'Registrar entrega efectiva',fields:[['pedido_id','ID de pedido','number','13'],['conductor_id','ID del conductor','number','11'],['resultado','Resultado','outcome','EXITOSA'],['motivo','Motivo si fue fallida','text','']]}}
 }
};
const state={section:'dashboard',module:'general',resource:'clientes',consulta:'pedidos',oper:'packing',op:'packing_validar',cPage:1,qPage:1,cTotal:0,qTotal:0,rows:[],consultRows:[]};
let timer=null,toastTimer=null;
async function api(url,options){
 const r=await fetch(url,{headers:{'Content-Type':'application/json'},...options});
 let d;try{d=await r.json()}catch(e){throw Error('El servidor no devolvió una respuesta válida.')}
 if(!r.ok)throw Error(d.error||'No se pudo completar la solicitud.');return d;
}
function toast(texto,error=false){const el=$('#toast');el.textContent=texto;el.className='show'+(error?' error':'');clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.className='',3500)}
function page(section){state.section=section;
 $$('.view').forEach(e=>e.classList.toggle('active',e.id==='view-'+section));
 $$('.nav-item').forEach(e=>e.classList.toggle('active',e.dataset.section===section));
 $('#breadcrumb').textContent={'dashboard':'Centro de control','gestion':'Gestión de registros','consultas':'Consultas y trazabilidad','operaciones':'Operaciones logísticas','insumos':'Insumos históricos','analitica':'Analítica y decisiones'}[section];
 $('#sidebar').classList.remove('open');
 if(section==='dashboard')loadDash();if(section==='gestion')loadCatalog();if(section==='consultas')loadConsultas();if(section==='insumos')loadHistoricos();if(section==='analitica')loadML();
}
function stateBadge(v){const s=str(v);let c='';
 if(/^(ENTREGADO|EXITOSA|VALIDADA|DISPONIBLE|RESUELTA|ENVIADA|FINALIZADA|CORRECTO)$/.test(s))c='good';
 else if(/(BLOQUEADO|INCORRECTO|FALLIDA|FALLIDA|NO_CONCRETADO)/.test(s))c='bad';
 else if(/(PENDIENTE|EN_RUTA|EN_DOMICILIO|PLANIFICADA|EN_CURSO)/.test(s))c='warn';
 return `<span class="badge-status ${c}">${esc(s.replaceAll('_',' '))}</span>`;
}
const cellValue=(k,v)=> /^(estado|estado_validacion|resultado|estado_envio|disponible|activo)$/.test(k)?stateBadge(v===1?'DISPONIBLE':v===0?'NO':v):esc(v);
function titles(obj){return Object.keys(obj||{}).map(k=>({cliente_id:'ID',vehiculo_id:'ID',empleado_id:'ID',fecha_prometida:'Compromiso',capacidad_m3:'Cap. m³',capacidad_kg:'Cap. kg',peso_kg:'Peso kg',volumen_m3:'Volumen m³',fecha_registro:'Registro',estado_validacion:'Estado',sku:'SKU'}[k]||k.replaceAll('_',' ')))}
function tabla(rows,onButtons){if(!rows.length)return '<div class="empty-table">No hay registros para los filtros seleccionados.</div>';
 const cols=Object.keys(rows[0]);return `<table><thead><tr>${titles(rows[0]).map(h=>`<th>${esc(h)}</th>`).join('')}<th>ACCIONES</th></tr></thead><tbody>${rows.map((r,i)=>`<tr>${cols.map(k=>`<td>${cellValue(k,r[k])}</td>`).join('')}<td class="actions">${onButtons(r,i)}</td></tr>`).join('')}</tbody></table>`;
}
function kvFields(rows){return Object.entries(rows||{}).map(([k,v])=>`<div class="detail-row"><b>${esc(k.replaceAll('_',' '))}</b><span>${esc(v)}</span></div>`).join('')}
function modal(titulo,kicker,body,actions=[]){$('#modalKicker').textContent=kicker;$('#modalTitle').textContent=titulo;$('#modalBody').innerHTML=body;$('#modalActions').innerHTML='';
 const closeBtn=document.createElement('button');closeBtn.className='btn btn-secondary';closeBtn.textContent='Cerrar';closeBtn.onclick=closeModal;$('#modalActions').append(closeBtn);
 for(const a of actions){const b=document.createElement('button');b.className='btn '+(a.danger?'btn-danger':'btn-primary');b.textContent=a.label;b.onclick=a.action;$('#modalActions').append(b)}
 $('#overlay').classList.add('show');}
function closeModal(){$('#overlay').classList.remove('show')}
function fieldHTML(f,value='',disabled=false){const [key,label,t,req]=f;const safe=esc(value??'');let field='';
 if(t==='bool')field=`<select name="${key}" ${disabled?'disabled':''}><option value="1" ${value==1?'selected':''}>Sí</option><option value="0" ${value==0?'selected':''}>No</option></select>`;
 else if(t==='roles')field=`<select name="${key}">${['OPERARIO_PACKING','SUPERVISOR_PACKING','OPERADOR_LOGISTICO','CONDUCTOR'].map(x=>`<option ${x===value?'selected':''}>${x}</option>`).join('')}</select>`;
 else field=`<input name="${key}" type="${t==='number'?'number':t==='date'?'date':t==='email'?'email':'text'}" ${t==='number'?'step="any" min="0.00001"':''} value="${safe}" ${req?'required':''} ${disabled?'disabled':''} autocomplete="off">`;
 return `<div class="field"><label for="f_${key}">${esc(label)}${req?' *':''}</label>${field}</div>`;
}
async function editar(r=null){const meta=catalogos[state.resource],id=r?.[meta.pk];const isEdit=!!r;
 const fields=meta.fields.filter(f=>!(isEdit&&f[0]===meta.pk));const today=new Date().toISOString().slice(0,10);
 const html=`<form class="modal-body-pad" id="crudForm"><div class="form-grid">${fields.map(f=>fieldHTML(f,isEdit?r[f[0]]:(f[0]==='fecha_registro'?today:f[2]==='bool'?1:''))).join('')}</div></form>`;
 modal(isEdit?'Editar '+meta.title.toLowerCase():'Registrar '+meta.title.toLowerCase(),'GESTIÓN DE REGISTROS',html,[{label:isEdit?'Guardar cambios':'Registrar',action:async()=>{
  const form=$('#crudForm');if(!form.reportValidity())return;
  const vals={};for(const f of fields){const x=form.elements.namedItem(f[0]);vals[f[0]]=x.value;}
  try{const url=`/api/catalogos/${state.resource}`+(isEdit?'/'+encodeURIComponent(id):'');await api(url,{method:isEdit?'PUT':'POST',body:JSON.stringify(vals)});closeModal();toast(isEdit?'Registro actualizado en la base de datos.':'Nuevo registro guardado correctamente.');loadCatalog();}catch(e){toast(e.message,true)}
 }}]);}
async function eliminar(r){const pk=catalogos[state.resource].pk;const id=r[pk];
 modal('Confirmar eliminación','ACCIÓN IRREVERSIBLE',`<div class="modal-body-pad"><p>¿Eliminar el registro <b>${esc(id)}</b> de <b>${esc(state.resource)}</b>?</p><p class="hint">Solo se permitirá si no tiene registros relacionados en la base de datos.</p></div>`,[{label:'Eliminar registro',danger:true,action:async()=>{try{await api(`/api/catalogos/${state.resource}/${encodeURIComponent(id)}`,{method:'DELETE'});closeModal();toast('Registro eliminado correctamente.');loadCatalog();}catch(e){toast(e.message,true)}}}]);}
async function loadCatalog(){const name=state.resource;let q=$('#catalogSearch').value.trim();let filtro=$('#catalogFilters select');const pars=new URLSearchParams({q,pagina:state.cPage});if(filtro?.value)pars.set(filtro.name,filtro.value);
 $('#catalogTable').innerHTML='<div class="loading">Consultando registros…</div>';
 try{const d=await api(`/api/catalogos/${name}?${pars}`);state.rows=d.rows;state.cTotal=d.total;
 $('#catalogTable').innerHTML=tabla(d.rows,(r,i)=>`<button class="small-button" data-edit="${i}">Editar</button><button class="small-button red" data-del="${i}">Eliminar</button>`);
 $('#catalogCount').textContent=`${nfmt(d.total)} registros · mostrando ${d.rows.length}`;$('#catalogPage').textContent=`Página ${d.pagina} / ${Math.max(1,Math.ceil(d.total/50))}`;
 $('#catalogPrev').disabled=d.pagina<=1;$('#catalogNext').disabled=d.pagina*50>=d.total;
 $$('#catalogTable [data-edit]').forEach(e=>e.addEventListener('click',()=>editar(state.rows[Number(e.dataset.edit)])));
 $$('#catalogTable [data-del]').forEach(e=>e.addEventListener('click',()=>eliminar(state.rows[Number(e.dataset.del)])));
 }catch(e){$('#catalogTable').innerHTML=`<div class="empty-table">${esc(e.message)}</div>`;toast(e.message,true)}
}
function resourceSwitch(name){state.resource=name;state.cPage=1;$('#catalogSearch').value='';
 $$('#resourceTabs [data-resource]').forEach(b=>b.classList.toggle('active',b.dataset.resource===name));
 let options={clientes:'',productos:'',vehiculos:'<select name="disponible"><option value="">Toda la flota</option><option value="1">Disponible</option><option value="0">No disponible</option></select>',empleados:'<select name="rol"><option value="">Todos los roles</option>'+['OPERARIO_PACKING','SUPERVISOR_PACKING','OPERADOR_LOGISTICO','CONDUCTOR'].map(x=>`<option value="${x}">${x.replaceAll('_',' ')}</option>`).join('')+'</select>'};
 $('#catalogFilters').innerHTML=options[name];$('#catalogFilters select')?.addEventListener('change',()=>{state.cPage=1;loadCatalog()});loadCatalog();}
function consultaSwitch(name){state.consulta=name;state.qPage=1;$('#consultaSearch').value='';
 $$('#consultaTabs [data-consulta]').forEach(b=>b.classList.toggle('active',b.dataset.consulta===name));
 const extras={pedidos:['canal',['APP','WEB']],notificaciones:['tipo',['PROXIMIDAD','ENTREGA_CONFIRMADA','REPROGRAMACION']]};const extra=$('#consultaExtra');extra.hidden=!extras[name];extra.name=extras[name]?.[0]||'';extra.innerHTML='<option value="">Todos los '+(name==='pedidos'?'canales':'tipos')+'</option>'+ (extras[name]?.[1]||[]).map(v=>`<option>${v}</option>`).join('');const [k,items]=consultas[name].filters;$('#consultaFilter').name=k;$('#consultaFilter').innerHTML='<option value="">Todos los '+(k==='resultado'?'resultados':'estados')+'</option>'+items.map(s=>`<option value="${esc(s)}">${esc(s.replaceAll('_',' '))}</option>`).join('');loadConsultas();}
async function loadConsultas(){let query=$('#consultaSearch').value.trim();const params=new URLSearchParams({q:query,pagina:state.qPage,anio:$("#consultaYear").value,trimestre:$("#consultaYear").value?$("#consultaQuarter").value:""});const filtro=$('#consultaFilter');if(filtro.value)params.set(filtro.name,filtro.value);const extra=$('#consultaExtra');if(extra.value)params.set(extra.name,extra.value);
 $('#consultaTable').innerHTML='<div class="loading">Cargando resultados…</div>';
 try{const d=await api(`/api/consultas/${state.consulta}?${params}`);state.consultRows=d.rows;state.qTotal=d.total;
 $('#consultaTable').innerHTML=tabla(d.rows,(r,i)=>`<button class="small-button" data-detail="${i}">Ver detalle →</button>`);
 $('#consultaCount').textContent=`${nfmt(d.total)} coincidencias · ${d.rows.length} visibles`;$('#consultaPage').textContent=`Página ${d.pagina} / ${Math.max(1,Math.ceil(d.total/50))}`;
 $('#consultaPrev').disabled=d.pagina<=1;$('#consultaNext').disabled=d.pagina*50>=d.total;
 $$('#consultaTable [data-detail]').forEach(b=>b.onclick=()=>detalle(state.consulta,state.consultRows[Number(b.dataset.detail)].id));
 }catch(e){$('#consultaTable').innerHTML=`<div class="empty-table">${esc(e.message)}</div>`;toast(e.message,true)}
}
async function detalle(tipo,id){try{const d=await api(`/api/detalle/${tipo}/${encodeURIComponent(id)}`);
 const sections=Object.entries(d).map(([name,content])=>{let body=Array.isArray(content)?content.length?content.map(x=>`<div style="padding:8px 0;border-bottom:1px solid #f1eff4">${kvFields(x)}</div>`).join(''):'<p class="hint">Sin registros asociados</p>':kvFields(content);
 return `<section class="detail-group"><h4>${esc(name.replaceAll('_',' '))}</h4>${body}</section>`}).join('');
 modal(consultas[tipo].title+' · '+id,'DETALLE DE REGISTRO',`<div class="modal-body-pad">${sections}</div>`);
 }catch(e){toast(e.message,true)}}
function donuts(rows){const total=rows.reduce((a,b)=>a+Number(b.valor),0);
 if(!total)return '<div class="chart-empty">No se encontraron registros en este período.</div>';
 let offset=0;const parts=rows.map((r,i)=>{const percent=Number(r.valor)/total*100;const current=offset;offset+=percent;
 return `<circle cx="100" cy="100" r="70" fill="none" stroke="${COLORS[i%COLORS.length]}" stroke-width="27" stroke-dasharray="${percent.toFixed(3)} ${(100-percent).toFixed(3)}" stroke-dashoffset="${(-current).toFixed(3)}" pathLength="100"><title>${esc(r.nombre)}: ${esc(r.valor)} (${percent.toFixed(1)}%)</title></circle>`}).join('');
 return `<div class="chart-body"><svg class="donut-svg" viewBox="0 0 200 200" role="img" aria-label="Distribución de registros"><g transform="rotate(-90 100 100)">${parts}</g><text x="100" y="101" fill="#3a2a52" font-size="30" font-weight="800" text-anchor="middle">${total}</text><text x="100" y="120" fill="#a6a0ad" font-size="10" text-anchor="middle">TOTAL</text></svg><ul class="legend">${rows.slice(0,8).map((r,i)=>`<li><span class="swatch" style="background:${COLORS[i%COLORS.length]}"></span><span>${esc(str(r.nombre).replaceAll('_',' '))}</span><strong>${nfmt(r.valor)}</strong></li>`).join('')}</ul></div>`;
}
function bars(rows){const mx=Math.max(1,...rows.map(r=>+r.valor));if(!rows.length)return '<div class="chart-empty">Sin registros para este período.</div>';
 return `<div class="bar-list">${rows.slice(0,9).map((r,i)=>`<div class="bar-row" title="${esc(r.nombre)} · ${esc(r.valor)}"><div class="bar-label">${esc(str(r.nombre).replaceAll('_',' '))}</div><div class="bar-track"><div class="bar-fill" style="width:${Math.max(3,Number(r.valor)/mx*100)}%;background:${COLORS[i%COLORS.length]}"></div></div><span class="bar-n">${nfmt(r.valor)}</span></div>`).join('')}</div>`;
}
function chartCard(title,subtitle,rows,kind='donut',idx=1){return `<article class="chart-card"><div class="chart-head"><div><h3>${esc(title)}</h3><small>${esc(subtitle)}</small></div><span class="chart-index">0${idx}</span></div>${kind==='donut'?donuts(rows):bars(rows)}</article>`;}
function kpi(label,note,value,icon){return `<article class="kpi"><div class="kpi-label">${esc(label)}</div><div class="kpi-icon">${icon}</div><div class="kpi-num">${typeof value==='number'?nfmt(value):esc(value)}</div><div class="kpi-meta">${esc(note)}</div></article>`;}
async function loadDash(){try{const month=$('#dashboardMonth').value;const d=await api('/api/dashboard?'+new URLSearchParams({mes:month,anio:$("#dashboardYear").value,trimestre:$("#dashboardYear").value?$("#dashboardQuarter").value:""}));const k=d.kpis,g=d.graficos;
 const sets={general:[['Pedidos registrados',k.pedidos,'Órdenes en la base','▤'],['Entregas efectivas',k.entregados,'Pedidos en estado entregado','✓'],['Rutas planificadas',k.rutas,'Planificación de flota','⇄'],['Efectividad de entrega',k.efectividad+'%','Sobre entregas registradas','◉']],
 packing:[['Pedidos totales',k.pedidos,'Órdenes rastreadas','▤'],['Validaciones correctas',(g.packing.find(x=>x.nombre==='VALIDADA')||{}).valor||0,'Unidades validadas','✓'],['Incidencias detectadas',k.incidencias,'Eventos de packing','!'],['Unidades pendientes',(g.packing.find(x=>x.nombre==='PENDIENTE')||{}).valor||0,'Pendientes de escaneo','◷']],
 ruteo:[['Rutas registradas',k.rutas,'Rutas de la flota','⇄'],['Rutas en curso',(g.rutas.find(x=>x.nombre==='EN_CURSO')||{}).valor||0,'Recorridos activos','↗'],['Rutas terminadas',(g.rutas.find(x=>x.nombre==='FINALIZADA')||{}).valor||0,'Rutas finalizadas','✓'],['Pedidos',k.pedidos,'Demanda logística','▤']],
 entrega:[['Entregas registradas',k.entregas_registradas,'Intentos terminados','▣'],['Entregas exitosas',(g.entregas.find(x=>x.nombre==='EXITOSA')||{}).valor||0,'Entregas completadas','✓'],['Notificaciones',k.notificaciones,'Mensajes a clientes','✉'],['Efectividad',k.efectividad+'%','Entrega efectiva / intentos','◉']]};
 $('#kpiGrid').innerHTML=sets[state.module].map(a=>kpi(a[0],a[2],a[1],a[3])).join('');
 const charts={general:[['Estados de pedidos','Distribución de situación operativa',g.estados,'donut'],['Pedidos por distrito','Concentración de destinos',g.distritos,'bar'],['Packing de unidades','Estados de validación',g.packing,'donut'],['Evolución de pedidos','Órdenes agrupadas por mes',g.mensual,'bar']],
 packing:[['Validación de unidades','Productos correctos, pendientes o bloqueados',g.packing,'donut'],['Estados de los pedidos','Ciclo operativo',g.estados,'bar']],
 ruteo:[['Estado de rutas','Planificadas, en curso y finalizadas',g.rutas,'donut'],['Demanda por distrito','Pedidos destinados a cada zona',g.distritos,'bar']],
 entrega:[['Resultados de entrega','Intentos exitosos y fallidos',g.entregas,'donut'],['Estado de los pedidos','Situación actual',g.estados,'bar']]};
 $('#chartGrid').innerHTML=charts[state.module].map((a,i)=>chartCard(a[0],a[1],a[2],a[3],i+1)).join('');
 $('#dashUpdated').textContent=`Última actualización: ${d.actualizado.replace('T',' ')} · ${d.modo} · Todos los datos provienen de las tablas del proyecto.`;
 $('#modePill').textContent=d.modo;$('#sidebarMode').textContent=d.modo;
 }catch(e){toast(e.message,true);$('#kpiGrid').innerHTML=`<div class="empty-table">${esc(e.message)}</div>`}}
function operSwitch(mod){state.oper=mod;state.op=Object.keys(actividades[mod].ops)[0];
 $$('#operationTabs button').forEach(b=>b.classList.toggle('active',b.dataset.oper===mod));operationForm();}
function operationForm(){const mod=actividades[state.oper],op=mod.ops[state.op];
 $('#operationTitle').textContent=mod.title;$('#operationDesc').textContent=mod.desc;
 $('#operationPicker').innerHTML='<select id="operationChoose">'+Object.entries(mod.ops).map(([k,o])=>`<option value="${k}" ${state.op===k?'selected':''}>${esc(o.title)}</option>`).join('')+'</select>';
 $('#operationChoose').onchange=e=>{state.op=e.target.value;operationForm()};
 $('#operationForm').innerHTML=`<div class="form-grid">${op.fields.map(f=>{const [key,label,t,value]=f;return `<div class="field ${key==='pedidos'||key==='motivo'?'full':''}"><label>${esc(label)}</label>${t==='check'?`<label><input type="checkbox" name="${key}" ${value===true?'checked':''}> Sí, he realizado la verificación</label>`:t==='outcome'?`<select name="${key}"><option value="EXITOSA">EXITOSA</option><option value="FALLIDA">FALLIDA</option></select>`:`<input name="${key}" type="${t==='number'?'number':'text'}" ${t==='number'?'step="any"':''} value="${esc(value)}" ${['sku','serie','motivo'].includes(key)?'':'required'}>`}</div>`}).join('')}</div>`;
}
async function executeOperation(e){e.preventDefault();if(!$('#operationForm').reportValidity())return;const form=$('#operationForm');const op=actividades[state.oper].ops[state.op];
 const values={};for(const [key,label,t] of op.fields){const input=form.elements.namedItem(key);values[key]=t==='check'?input.checked:input.value;}
 const btn=$('#runOperation');btn.disabled=true;btn.textContent='Procesando operación…';
 try{const d=await api('/api/operaciones/'+state.op,{method:'POST',body:JSON.stringify(values)});
 $('#operationResult').className='result-json';$('#operationResult').textContent=JSON.stringify({correcto:true,resultado:d},null,2);
 toast('Operación ejecutada y registrada en la base.');
 }catch(err){$('#operationResult').className='result-json';$('#operationResult').textContent=JSON.stringify({correcto:false,error:err.message},null,2);toast(err.message,true)}
 finally{btn.disabled=false;btn.innerHTML='Ejecutar operación <span>→</span>';}
}
function debounce(fn){clearTimeout(timer);timer=setTimeout(fn,260)}
function wire(){
 $$('#mainNav [data-section]').forEach(b=>b.onclick=()=>page(b.dataset.section));$('#menuToggle').onclick=()=>$('#sidebar').classList.toggle('open');
 $('#refreshDashboard').onclick=loadDash;$('#dashboardMonth').onchange=()=>{$('#dashboardYear').value='';$('#dashboardQuarter').value='';loadDash()};for(const id of ['dashboardYear','dashboardQuarter'])$('#'+id).onchange=()=>{$('#dashboardMonth').value='';if(!$('#dashboardYear').value)$('#dashboardQuarter').value='';loadDash()};
 $$('#dashboardModules button').forEach(b=>b.onclick=()=>{state.module=b.dataset.module;$$('#dashboardModules button').forEach(x=>x.classList.toggle('active',x===b));loadDash()});
 $$('#resourceTabs button').forEach(b=>b.onclick=()=>resourceSwitch(b.dataset.resource));
 $('#catalogSearch').addEventListener('input',()=>debounce(()=>{state.cPage=1;loadCatalog()}));
 $('#catalogReload').onclick=loadCatalog;$('#addRecord').onclick=()=>editar();
 $('#catalogPrev').onclick=()=>{if(state.cPage>1){state.cPage--;loadCatalog()}};
 $('#catalogNext').onclick=()=>{if(state.cPage*50<state.cTotal){state.cPage++;loadCatalog()}};
 $$('#consultaTabs button').forEach(b=>b.onclick=()=>consultaSwitch(b.dataset.consulta));
 $('#consultaSearch').addEventListener('input',()=>debounce(()=>{state.qPage=1;loadConsultas()}));
 for(const id of ['consultaYear','consultaQuarter'])$('#'+id).onchange=()=>{if(!$('#consultaYear').value)$('#consultaQuarter').value='';state.qPage=1;loadConsultas()};$('#consultaExtra').onchange=()=>{state.qPage=1;loadConsultas()};$('#consultaFilter').onchange=()=>{state.qPage=1;loadConsultas()};
 $('#consultaClear').onclick=()=>{$('#consultaSearch').value='';$('#consultaFilter').value='';$('#consultaExtra').value='';$('#consultaYear').value='';$('#consultaQuarter').value='';state.qPage=1;loadConsultas()};
 $('#consultReload').onclick=loadConsultas;
 $('#consultaPrev').onclick=()=>{if(state.qPage>1){state.qPage--;loadConsultas()}};
 $('#consultaNext').onclick=()=>{if(state.qPage*50<state.qTotal){state.qPage++;loadConsultas()}};
 $$('#operationTabs button').forEach(b=>b.onclick=()=>operSwitch(b.dataset.oper));
 $('#operationForm').onsubmit=executeOperation;
 $('#modalClose').onclick=closeModal;$('#overlay').onclick=e=>{if(e.target.id==='overlay')closeModal()};document.onkeydown=e=>{if(e.key==='Escape')closeModal()};
}
wire();initHistoricos();loadDash();resourceSwitch('clientes');consultaSwitch('pedidos');operSwitch('packing');


// ===== INSTRUMENTACIÓN PARA PRÓXIMOS LABORATORIOS =====
let historicoCatalogo=null;
const histParams=()=>new URLSearchParams({anio:$('#histYear').value,trimestre:$('#histQuarter').value});
function histMeta(tipo){return historicoCatalogo?.capturas?.[tipo]||null}
function fillHistoricalSelect(){
 if(!historicoCatalogo)return;
 const all=[...Object.entries(historicoCatalogo.fuentes),...Object.entries(historicoCatalogo.capturas)];
 $('#histDataset').innerHTML=all.map(([key,val])=>`<option value="${esc(key)}">${esc(val.titulo)}</option>`).join('');
 $('#histCaptureType').innerHTML=Object.entries(historicoCatalogo.capturas).map(([key,val])=>`<option value="${esc(key)}">${esc(val.titulo)}</option>`).join('');
 renderHistoricalForm();
}
async function initHistoricos(){
 try{historicoCatalogo=await api('/api/insumos/catalogo');fillHistoricalSelect()}
 catch(e){console.warn('No se pudo cargar el catálogo de insumos',e)}
}
function renderHistoricalForm(){
 const t=histMeta($('#histCaptureType').value);if(!t)return;
 const labels=[['fecha_evento','Fecha / hora observada','datetime-local'],['referencia','ID o referencia de archivo','text']];
 const fields=labels.map(([key,label,tipo])=>`<label class="field"><span>${esc(label)}</span><input name="${key}" type="${tipo}" ${key==='fecha_evento'?'required':''} placeholder="${key==='referencia'?'Opcional':''}"></label>`);
 for(const [key,arr] of Object.entries(t.campos)){
  const tipo=arr[0],label=arr[1];let widget='';
  if(tipo==='booleano')widget=`<select name="${esc(key)}"><option value="">Sin dato</option><option value="1">Sí</option><option value="0">No</option></select>`;
  else widget=`<input name="${esc(key)}" type="${tipo==='entero'||tipo==='decimal'?'number':tipo==='fecha_hora'?'datetime-local':'text'}" ${tipo==='entero'||tipo==='decimal'?'min="0" step="'+(tipo==='entero'?'1':'any')+'"':''} placeholder="Opcional">`;
  fields.push(`<label class="field"><span>${esc(label)}</span>${widget}</label>`);
 }
 $('#histCaptureForm').innerHTML=fields.join('');
}
function historicalRowsTable(rows){
 if(!rows.length)return '<div class="empty-table">No hay registros para este período. Puedes importar datos de otra temporada.</div>';
 const keys=Object.keys(rows[0]).filter(k=>k!=='insumo_id').slice(0,20);
 return `<table><thead><tr>${keys.map(k=>`<th>${esc(k.replaceAll('_',' '))}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${keys.map(k=>`<td>${esc(r[k])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}
function historicalCoverageTable(sets){
 return `<table><thead><tr><th>Dataset</th><th>Registros</th><th>Períodos</th><th>Campos disponibles</th></tr></thead><tbody>${sets.map(s=>`<tr><td>${esc(s.titulo)}${s.captura?' <span class="badge-status">Captura adicional</span>':''}</td><td>${nfmt(s.total)}</td><td>${nfmt(s.periodos)}</td><td>${s.cobertura_pct===null?'Sin muestra':`<span class="coverage-line"><span style="width:${s.cobertura_pct}%"></span></span> ${s.cobertura_pct}%`}</td></tr>`).join('')}</tbody></table>`;
}
function historicalSeries(rows){
 if(!rows.length)return '<div class="empty-table">Aún no hay períodos observados para los filtros seleccionados.</div>';
 const max=Math.max(...rows.map(r=>r.total),1);
 return `<div class="history-period-chart">${rows.map(r=>`<div class="history-bar-group"><span class="history-bar-number">${nfmt(r.total)}</span><div class="history-bar ${r.faltante?'history-bar-empty':''}" style="height:${r.faltante?6:Math.max(6,r.total/max*160)}px"></div><span class="history-bar-label">${esc(r.periodo)}</span></div>`).join('')}</div>`;
}
async function loadHistoricos(){
 try{
  if(!historicoCatalogo){await initHistoricos();if(!historicoCatalogo)return}
  const data=await api('/api/insumos/resumen?'+histParams());
  const old=$('#histYear').value;const years=[...new Set([...(data.anios_ventana||[]),2023,2024,2025,2026])].sort((a,b)=>a-b);
  $('#histYear').innerHTML='<option value="">Todos los años</option>'+years.map(y=>`<option value="${y}" ${old===String(y)?'selected':''}>${y}</option>`).join('');
  const records=data.datasets.reduce((s,x)=>s+x.total,0);
  const withData=data.datasets.filter(x=>x.total>0).length;
  const periods=data.trimestres_observados;
  const cards=[['Registros disponibles',records,'Incluye datos operativos y capturas','▤'],['Conjuntos con datos',withData,'De '+data.datasets.length+' fuentes previstas','▦'],['Trimestres con datos',periods,'De '+data.trimestres_esperados+' trimestres de la ventana','◷'],['Trimestres sin registros',data.trimestres_sin_datos,'Históricos pendientes por conseguir','!']];
  $('#histKpis').innerHTML=cards.map(c=>kpi(c[0],c[2],nfmt(c[1]),c[3])).join('');
  $('#histCoverage').innerHTML=historicalCoverageTable(data.datasets);
  $('#histChart').innerHTML=historicalSeries(data.historico_por_periodo);
  $('#histNotice').textContent=data.leyenda;
  await loadHistoricalRows();
 }catch(e){toast(e.message,true);$('#histKpis').innerHTML='<div class="empty-table">'+esc(e.message)+'</div>'}
}
async function loadHistoricalRows(){
 try{const tipo=$('#histDataset').value;if(!tipo)return;
 const params=histParams();params.set('tipo',tipo);
 const d=await api('/api/insumos/registros?'+params);
 $('#histRowsInfo').textContent=`${nfmt(d.total)} registros para el período seleccionado · Vista previa máxima de 20 filas · CSV disponible para exportación`;
 $('#histRows').innerHTML=historicalRowsTable(d.rows);
 }catch(e){toast(e.message,true)}
}
function historicoDownload(plantilla=false){
 const tipo=plantilla?$('#histCaptureType').value:$('#histDataset').value;
 const params=histParams();params.set('tipo',tipo);
 const url=(plantilla?'/api/insumos/plantilla?':'/api/insumos/exportar?')+params;
 // Activación directa por interacción real; no se exportan datos no seleccionados.
 const a=document.createElement('a');a.href=url;a.download='';document.body.appendChild(a);a.click();a.remove();
}
function histOrigen(){
 const v=$('#histSimulated').value;if(!v)throw Error('Selecciona si el lote proviene de datos reales o simulados.');
 const fuente=$('#histSource').value.trim();if(fuente.length<3)throw Error('Escribe la fuente del histórico.');
 return {fuente,simulado:v==='sim'};
}
async function guardarHistorico(ev){
 ev.preventDefault();const tipo=$('#histCaptureType').value;
 try{
  const origen=histOrigen();const values={};new FormData($('#histCaptureForm')).forEach((v,k)=>values[k]=String(v).trim());
  if(!values.fecha_evento)throw Error('Selecciona la fecha observada.');
  values.fecha_evento=values.fecha_evento.replace('T',' ');
  for(const [key,[kind]] of Object.entries(histMeta(tipo).campos)){
   if(kind==='fecha_hora' && values[key])values[key]=values[key].replace('T',' ');
  }
  const r=await api('/api/insumos/capturar',{method:'POST',body:JSON.stringify({tipo,fila:values,...origen})});
  $('#histCaptureResult').textContent=`Guardado: ${r.insertados} observación(es). Duplicados omitidos: ${r.duplicados_omitidos}.`;
  toast('Observación histórica registrada en la base de datos.');
  $('#histCaptureForm').reset();await loadHistoricos();
 }catch(e){toast(e.message,true)}
}
async function importarHistorico(){
 try{
  const f=$('#histCsvFile').files[0];if(!f)throw Error('Selecciona primero un archivo .csv.');
  if(!/\.csv$/i.test(f.name))throw Error('El archivo debe tener formato CSV.');
  if(f.size>450000)throw Error('CSV superior a 450 KB; divídelo por trimestre.');
  const origen=histOrigen();const csv=await f.text();
  const r=await api('/api/insumos/importar',{method:'POST',body:JSON.stringify({tipo:$('#histCaptureType').value,csv,...origen})});
  $('#histCaptureResult').textContent=`Importados: ${r.insertados}; registros repetidos omitidos: ${r.duplicados_omitidos}. Fuente: ${r.fuente}.`;
  toast(`CSV cargado: ${r.insertados} observaciones nuevas.`);
  $('#histCsvFile').value='';await loadHistoricos();
 }catch(e){toast(e.message,true)}
}
function wireHistoricos(){
 $('#histYear').onchange=loadHistoricos;$('#histQuarter').onchange=loadHistoricos;
 $('#histRefresh').onclick=loadHistoricos;$('#histDataset').onchange=loadHistoricalRows;
 $('#histDownload').onclick=()=>historicoDownload(false);$('#histCaptureType').onchange=renderHistoricalForm;
 $('#histCaptureForm').onsubmit=guardarHistorico;
 $('#histTemplate').onclick=()=>historicoDownload(true);$('#histImport').onclick=importarHistorico;
}
wireHistoricos();

// LABORATORIO 10: resultados evaluados y recomendaciones almacenadas.
let mlState=null;
const pct=x=>x==null?'—':(100*x).toFixed(1)+'%';
const numML=x=>x==null?'—':Number(x).toLocaleString('es-PE',{maximumFractionDigits:2});
function mlTable(headers,rows){return '<table><thead><tr>'+headers.map(h=>`<th>${esc(h)}</th>`).join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>`<td>${esc(x??'—')}</td>`).join('')+'</tr>').join('')+'</tbody></table>'}
function renderML(){const data=mlState,r=data.evaluacion;$('#mlStatus').textContent=`${data.historicos} pedidos históricos dummy en BD. ${r?'Evaluación '+r.fecha_hora+' · '+r.corte:'Pulsa Entrenar y evaluar para ejecutar los modelos.'}`;
 if(!r){$('#mlKpis').innerHTML=kpi('Pedidos dummy','Históricos disponibles',data.historicos,'▤');$('#mlMetrics').innerHTML='<article class="panel ml-metric">Aún no hay evaluación guardada.</article>';$('#mlPeriods').innerHTML='';return}
 const p=r.packing,e=r.eta,z=r.ruteo;
 $('#mlKpis').innerHTML=[kpi('F1 · Packing','Prueba 2025 · clase incidencia',pct(p.modelo.f1),'◎'),kpi('MAE · ETA','Minutos de error absoluto medio',numML(e.modelo.mae),'◷'),kpi('Ahorro de distancia','Rutas históricas, proxy geométrico',numML(z.ahorro_pct)+'%','⇄'),kpi('Capacidad','Rutas con exceso de peso / volumen',z.violaciones,'✓')].join('');
 $('#mlMetrics').innerHTML=`<article class="panel ml-metric"><h2>Packing · Random Forest</h2><p>${p.n_train} entrenamiento · ${p.n_test} prueba · ${p.positivos_test} incidencias en prueba. Umbral ${p.umbral}; referencia: predecir clase mayoritaria.</p>${mlTable(['Métrica','Modelo','Base'],[['Accuracy',pct(p.modelo.accuracy),pct(p.referencia.accuracy)],['Precision',pct(p.modelo.precision),pct(p.referencia.precision)],['Recall',pct(p.modelo.recall),pct(p.referencia.recall)],['F1',pct(p.modelo.f1),pct(p.referencia.f1)],['ROC AUC',numML(p.modelo.auc),numML(p.referencia.auc)]])}<p><b>Matriz real × predicho</b></p>${mlTable(['','Normal','Incidencia'],[['Normal',...p.modelo.matriz[0]],['Incidencia',...p.modelo.matriz[1]]])}<p>Detecta incidencias a costa de falsas alarmas; no sustituye la validación obligatoria.</p></article>
 <article class="panel ml-metric"><h2>Entrega · Random Forest</h2><p>${e.n_train} entrenamiento · ${e.n_test} prueba. Predice minutos hasta la siguiente llegada desde GPS, velocidad, tráfico y calendario.</p>${mlTable(['Métrica','Modelo','Base'],[['MAE (min)',numML(e.modelo.mae),numML(e.referencia.mae)],['RMSE (min)',numML(e.modelo.rmse),numML(e.referencia.rmse)],['Error ≤ 10 min',pct(e.modelo.dentro_10),pct(e.referencia.dentro_10)]])}<p>Referencia: ETA inicial almacenado. Menor error es mejor. No representa tráfico real.</p></article>
 <article class="panel ml-metric"><h2>Ruteo · Held–Karp</h2><p>${z.rutas} rutas; reordenamiento exacto de paradas para vehículo asignado y retorno al depósito.</p>${mlTable(['Indicador','Resultado'],[['Distancia original (km)',numML(z.base_km)],['Distancia óptima (km)',numML(z.opt_km)],['Reducción',numML(z.ahorro_pct)+'%'],['Excesos de capacidad',z.violaciones]])}<p>Distancia Haversine × 1.25. Óptimo solo bajo esa matriz y conjunto fijo; no contempla ventanas ni tráfico vial.</p></article>`;
 renderMLPeriods();}
function renderMLPeriods(){const r=mlState?.evaluacion;if(!r)return;const y=$('#mlYear').value,t=$('#mlQuarter').value,rows=r.trimestres.filter(x=>(!y||x.periodo.startsWith(y))&&(!t||x.periodo.endsWith('T'+t)));const max=Math.max(1,...rows.map(x=>x.pedidos));$('#mlChart').innerHTML=rows.map(x=>`<div class="ml-bar-row"><span>${esc(x.periodo)}</span><div class="ml-bar-track"><div class="ml-bar-fill" style="width:${100*x.pedidos/max}%"></div></div><span>${x.pedidos} pedidos</span></div>`).join('');$('#mlPeriods').innerHTML=mlTable(['Período','Pedidos','Incidencias','Rutas','Km base','Km óptimo','Ahorro','F1 prueba','MAE ETA prueba','MAE base'],rows.map(x=>[x.periodo,x.pedidos,x.incidencias,x.rutas,numML(x.base_km),numML(x.opt_km),numML(x.ahorro_pct)+'%',pct(x.packing_f1),numML(x.eta_mae),numML(x.eta_base_mae)]));}
function renderMLOptions(){const k=$('#mlKind').value,arr=mlState?.opciones?.[k==='ruteo'?'rutas':k]||[];const old=$('#mlRef').value;$('#mlRef').innerHTML=arr.map(x=>`<option value="${x.ruta_id||x.unidad_id||x.pedido_id}">${esc(x.codigo_ruta||x.codigo_pedido)}${x.estado?' · '+esc(x.estado):''}${x.sku?' · '+esc(x.sku):''} (#${x.ruta_id||x.unidad_id||x.pedido_id})</option>`).join('');if([...$('#mlRef').options].some(x=>x.value===old))$('#mlRef').value=old;$('#mlParams').innerHTML=k==='packing'?'<label class="field"><span>Hora (0–23)</span><input id="mlHour" type="number" min="0" max="23" value="16"></label><label class="field"><span>Mes (1–12)</span><input id="mlMonth" type="number" min="1" max="12" value="11"></label>':k==='eta'?'<label class="field"><span>Tráfico observado</span><select id="mlTraffic"><option>MODERADO</option><option>FLUIDO</option><option>ALTO</option></select></label>':'<span class="hint">Máx. 12 paradas; ruta fija.</span>';$('#mlDecide').disabled=!arr.length;}
function renderMLSaved(){const rows=mlState.guardados,e=mlState.evidencia;$('#mlEvidence').innerHTML=`<strong>${e.ejecuciones} ejecuciones de evaluación y ${e.recomendaciones} recomendaciones persistidas en BD</strong><p>${e.cohorte.map(x=>`${x.anio}: ${x.pedidos} pedidos / ${x.rutas} rutas`).join(' · ')}</p>`;$('#mlSaved').innerHTML=rows.length?'<table><thead><tr><th>ID</th><th>Fecha</th><th>Herramienta</th><th>Referencia</th><th>Resultado persistido</th><th>Detalle</th></tr></thead><tbody>'+rows.map(x=>{const r=JSON.parse(x.resultado_json);const val=x.herramienta==='ocr'?r.resultado:x.herramienta==='asignacion'?`${r.modelo.asignados} pedidos · ${r.modelo.camiones} vehículos · ${r.modelo.km} km`:x.herramienta==='packing'?`${r.riesgo_pct}% · ${r.prioridad}`:x.herramienta==='eta'?`${r.minutos} min · ETA ${r.eta}`:`${r.base_km} → ${r.opt_km} km · ${r.ahorro_pct}%`;return `<tr><td>${x.recomendacion_id}</td><td>${esc(x.fecha_hora)}</td><td>${esc(x.herramienta)}</td><td>${esc(x.referencia)}</td><td>${esc(val)}</td><td><button class="small-button" data-mlsaved="${x.recomendacion_id}">Ver</button></td></tr>`}).join('')+'</tbody></table>':'<p class="hint">No se han guardado recomendaciones.</p>';$$('[data-mlsaved]').forEach(b=>b.onclick=()=>{const v=rows.find(x=>x.recomendacion_id===Number(b.dataset.mlsaved));const el=$('#mlSavedDetail');el.hidden=false;el.innerHTML=`<strong>Registro #${v.recomendacion_id} · Ejecución ${esc(v.ejecucion_id)}</strong><pre style="white-space:pre-wrap;font-size:12px">${esc(JSON.stringify({entrada:JSON.parse(v.entrada_json),resultado:JSON.parse(v.resultado_json)},null,2))}</pre>`})}

async function loadML(){try{mlState=await api('/api/analitica/resumen');renderML();renderMLOptions();renderMLSaved()}catch(e){toast(e.message,true)}}
async function mlRun(path,body,btn){const old=btn.textContent;btn.disabled=true;btn.textContent='Procesando…';try{const r=await api('/api/analitica/'+path,{method:'POST',body:JSON.stringify(body)});await loadML();return r}catch(e){toast(e.message,true);$('#mlDecision').textContent=e.message;return null}finally{btn.disabled=false;btn.textContent=old}}
$('#mlSeed').onclick=async()=>{if(confirm('Añadir históricos ficticios 2023–noviembre 2026 a la BD de prácticas, sin borrar registros existentes. ¿Continuar?')){const r=await mlRun('cargar',{confirmar:true},$('#mlSeed'));if(r)toast(r.estado+' · '+r.pedidos+' pedidos')}};
$('#mlTrain').onclick=async()=>{const r=await mlRun('entrenar',{},$('#mlTrain'));if(r)toast('Modelos evaluados y métricas guardadas')};
$('#mlYear').onchange=renderMLPeriods;$('#mlQuarter').onchange=renderMLPeriods;$('#mlKind').onchange=renderMLOptions;$('#mlRefresh').onclick=loadML;
$('#mlDecide').onclick=async()=>{const k=$('#mlKind').value,body={herramienta:k,id:$('#mlRef').value};if(k==='packing'){body.hora=$('#mlHour').value;body.mes=$('#mlMonth').value}if(k==='eta')body.trafico=$('#mlTraffic').value;const r=await mlRun('decidir',body,$('#mlDecide'));if(!r)return;const detail=k==='packing'?`<p><strong>Puntaje de riesgo: ${numML(r.riesgo_pct)}%</strong> · prioridad ${esc(r.prioridad)}</p>`:k==='eta'?`<p><strong>ETA ${esc(r.eta)}</strong> · ${numML(r.minutos)} min desde GPS ${esc(r.fecha_gps)} · base ${numML(r.referencia_min)} min</p>`:`<p><strong>${numML(r.base_km)} → ${numML(r.opt_km)} km</strong> · ahorro ${numML(r.ahorro_pct)}% · capacidad ${r.factible?'cumple':'excedida'} (${numML(r.peso_kg)}/${numML(r.capacidad_kg)} kg; ${numML(r.volumen_m3)}/${numML(r.capacidad_m3)} m³)</p><p class="ml-orders"><b>Orden original:</b> ${esc(r.orden_actual.join(' → '))}<br><b>Orden recomendado:</b> ${esc(r.orden_recomendado.join(' → '))}</p>`;$('#mlDecision').innerHTML=`<h3>Recomendación guardada #${r.recomendacion_id}</h3>${detail}<p>${esc(r.recomendacion)}</p><div class="ml-id">${esc(r.origen)} · Ejecución ${esc(r.ejecucion_id)}</div>`;toast('Recomendación guardada en BD')};

$('#planRun').onclick=async()=>{const r=await mlRun('planificar',{salida:$('#planStart').value,trafico:$('#planTraffic').value},$('#planRun'));if(!r)return;const m=r.modelo,b=r.referencia,f=r.fifo_rutas||b;$('#planResult').innerHTML=`<h3>Plan guardado #${r.recomendacion_id}</h3>${mlTable(['KPI','FIFO','FIFO + rutas','MILP + rutas'],[['Pedidos asignados',b.asignados,f.asignados,m.asignados],['Vehículos',b.camiones,f.camiones,m.camiones],['Km',b.km,f.km,m.km],['Km/pedido',b.km_pedido,f.km_pedido,m.km_pedido],['Costo estimado S/',b.costo_estimado,f.costo_estimado,m.costo_estimado],['Atrasos por fecha',b.atrasos_fecha,f.atrasos_fecha,m.atrasos_fecha]])}<p>${esc(r.solver)} · No asignados: ${esc(r.no_asignados.join(', ')||'ninguno')}</p>${m.rutas.map(v=>`<h3>${esc(v.placa)} · ${v.km} km · carga ${v.uso_kg}% · volumen ${v.uso_m3}%</h3>${mlTable(['Pedido','ETA','Promesa','Atraso'],v.paradas.map(p=>[p.pedido,p.eta,p.promesa,p.atraso_fecha?'Sí':'No']))}`).join('')}<p>${esc(r.supuestos)}</p>`};

$('#validarRun').onclick=async()=>{const r=await mlRun('validar',{},$('#validarRun'));if(!r)return;const v=r.validacion;$('#validarResult').innerHTML='<h3>Validación temporal</h3>'+mlTable(['Año','Casos ETA','F1 RF','F1 logística','AUC RF','MAE ETA','MAE base'],['2025','2026'].map(y=>[y,v[y].n,pct(v[y].packing.f1),pct(v[y].logistica.f1),v[y].packing.auc,v[y].eta.mae,v[y].base.mae]))+'<p>ETA encadenado 2026: '+numML(v.encadenado.mae)+' min de MAE. Reproducción histórica, no predicción ex ante.</p><h3>Escenarios simulados</h3>'+mlTable(['Escenario','Pedidos','FIFO km','FIFO + rutas km','MILP km','Asignados FIFO','Asignados MILP','Camiones MILP'],Object.entries(r.escenarios).map(([k,z])=>[k,z.total,z.referencia.km,z.fifo_rutas.km,z.modelo.km,z.referencia.asignados,z.modelo.asignados,z.modelo.camiones]))+'<p>Flota simulada; no modifica pedidos ni vehículos reales.</p>'};

$('#ocrRun').onclick=async()=>{const b=$('#ocrRun'),f=$('#ocrImage').files[0],out=$('#ocrResult');if(!f){out.textContent='Seleccione una imagen.';return;}b.disabled=true;try{const bitmap=await createImageBitmap(f);const c=document.createElement('canvas'),scale=Math.min(1,1400/Math.max(bitmap.width,bitmap.height));c.width=Math.round(bitmap.width*scale);c.height=Math.round(bitmap.height*scale);c.getContext('2d').drawImage(bitmap,0,0,c.width,c.height);const imagen=c.toDataURL('image/jpeg',0.75).split(',')[1];const r=await api('/api/ocr',{method:'POST',body:JSON.stringify({unidad_id:Number($('#ocrUnit').value),imagen})});out.textContent=JSON.stringify(r,null,2);await loadML();}catch(e){out.textContent=e.message;}finally{b.disabled=false;}};
