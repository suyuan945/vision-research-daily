/* Local-only, versioned research state. No secrets or private data sent to GitHub. */
(function(){
 const KEY="vision-research-v2";
 function empty(){return {version:2,papers:{}}}
 function sanitize(raw){
  const state=empty(); if(!raw||typeof raw!=="object")return state;
  const rows=raw.papers&&typeof raw.papers==="object"?raw.papers:{};
  for(const [id,item] of Object.entries(rows)){
   if(!/^\d{4}\.\d{4,5}$/.test(id)||!item||typeof item!=="object")continue;
   const status=["unread","reading","reproduce","done"].includes(item.status)?item.status:"unread";
   const starred=item.starred===true;
   const note=typeof item.note==="string"?item.note.slice(0,5000):"";
   if(starred||status!=="unread"||note)state.papers[id]={starred,status,note};
  }
  return state;
 }
 function read(){try{return sanitize(JSON.parse(localStorage.getItem(KEY)||"{}"))}catch{return empty()}}
 function save(v){localStorage.setItem(KEY,JSON.stringify(sanitize(v)));window.dispatchEvent(new Event("research-state-change"))}
 function get(id){return read().papers[id]||{starred:false,status:"unread",note:""}}
 function set(id,fields){if(!/^\d{4}\.\d{4,5}$/.test(id))return;const data=read();data.papers[id]={...get(id),...fields};save(data)}
 function exportData(){const file=new Blob([JSON.stringify({...read(),exported_at:new Date().toISOString()},null,2)],{type:"application/json"});const url=URL.createObjectURL(file);const a=document.createElement("a");a.href=url;a.download="vision-research-favorites.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 async function importData(file){if(!file||file.size>1024*1024)throw Error("备份文件不可超过1MB");const raw=JSON.parse(await file.text());if(raw.version!==2||!raw.papers||typeof raw.papers!=="object")throw Error("不是有效的V2收藏备份");const source=sanitize(raw);const target=read();target.papers={...target.papers,...source.papers};save(target);return Object.keys(source.papers).length}
 function aiPrompt(paper){
  return "请深入解读以下研究论文：\n标题："+paper.title+"\narXiv："+paper.url+"\n技术标签："+(paper.tags||[]).join("、")+"\n\n"
  +"请优先阅读论文原文、方法框架图及关键实验，不要仅依据标题或摘要推测内容；若无法获得原文，请明确说明核实范围。\n\n"
  +"按照以下结构进行中文技术解读：\n"
  +"1. 论文概述：核心问题、研究动机、任务定义、输入输出及基本假设。\n"
  +"2. 核心方法与创新（重点）：梳理整体 Pipeline、关键模块及数据流；解释技术原理、训练与推理机制及设计动机；对比相关代表性工作，分析本质区别与创新价值。必要时结合公式、框架图或伪代码。\n"
  +"3. 实验结果与局限：总结主要数据集、关键定量指标、Baseline 对比与重要消融结论，说明实际收益、失败场景和局限性。\n"
  +"4. 技术价值与适用性：根据论文方向选择相关维度，分析关键能力、适用条件、技术瓶颈、工程价值及可迁移的设计。例如：三维重建关注几何一致性、稀疏视角与位姿依赖；动态重建关注时序一致性、多机位与长序列；视频生成关注时序一致性、长度与真实信息保留；多视角生成关注跨视角一致性与相机控制；世界模型关注交互、状态持续与空间记忆；可控生成关注控制精度与几何约束。\n"
  +"5. 开源与使用情况：核实项目主页、代码、模型权重、数据及在线 Demo 的开放状态，提供有效链接；说明是否支持自有数据推理及已知的运行门槛。\n\n"
  +"要求：重点展开核心方法，其他部分简明扼要；根据论文复杂度调整篇幅，不强行覆盖无关内容。区分论文明确结论与技术推断，关键结论注明原文章节、图表或公式依据。无法核实的信息明确标注未知，不编造数字、链接或结论。";
 }
 async function copyPrompt(paper){
  const value=aiPrompt(paper);
  try{await navigator.clipboard.writeText(value);return true}catch{
   const text=document.createElement("textarea");text.value=value;text.style.position="fixed";text.style.opacity="0";document.body.append(text);text.select();
   const success=document.execCommand("copy");text.remove();return success;
  }
 }
 window.ResearchStore={read,get,set,exportData,importData,copyPrompt,aiPrompt};
})();
