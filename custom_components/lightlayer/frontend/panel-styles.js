/* LightLayer panel styles, kept separate to reduce the entry module size. */
export const STYLES = `
.branch-tuning [data-action="move-light"],.branch-tuning [data-action="remove-light"]{display:none}
[data-branch-row]{display:grid;gap:12px;padding:14px;border:1px solid var(--lightlayer-line);border-radius:12px}
[data-branch-row] .inline{flex-wrap:wrap}
[data-grip]{cursor:grab}
#branch-preview,#branch-bulbs{min-width:0;overflow-wrap:anywhere}
#branch-preview .inline>div{max-width:100%}

.ll-interpolation{display:flex;align-items:center;gap:8px 12px;flex-wrap:wrap;margin:12px 0}
.ll-interpolation>div{display:inline-flex;max-width:100%;border:1px solid var(--lightlayer-line);border-radius:10px;overflow:hidden}
.ll-interpolation .btn{min-height:40px;padding:6px 14px;border:0;border-radius:0;background:transparent}
.ll-interpolation .btn[aria-pressed=true]{color:var(--primary-text-color);font-weight:700;background:color-mix(in srgb,var(--primary-color,#03a9f4) 20%,transparent);box-shadow:inset 0 -3px var(--primary-color,#03a9f4)}
.ll-interpolation .btn:focus-visible{outline-offset:-3px}
.ll-interpolation small{flex:1 1 270px;margin:0}
.ll-week{display:grid;gap:8px;margin:0 0 16px;min-width:0}
.ll-week .inline{flex-wrap:wrap;gap:6px}
.ll-week .ll-schedule{display:grid;gap:3px;text-align:left;border-left:4px solid var(--tab-color);overflow-wrap:anywhere;white-space:normal;max-width:100%}
.ll-schedule small{font-size:12px;color:var(--secondary-text-color);font-weight:400}
.ll-legend span:before{content:"";display:inline-block;width:25px;border-top:2px dashed var(--tab-color);margin-right:5px;vertical-align:middle}
.ll-legend span.current:before{border-top-style:solid}
.ll-plot .ll-overlay{stroke-width:2;stroke-dasharray:6 4;opacity:.85}
.ll-color-row{position:absolute;height:7px;left:0;right:0;border-left:6px solid;pointer-events:none}
.ll-week [data-comparison],.ll-legend span{overflow-wrap:anywhere;min-width:0;font-variant-numeric:tabular-nums}
.ll-point-editor [data-transfer][hidden]{display:none}
.ll-copy-days .btn{font-size:13px;padding:5px 3px;white-space:normal}
.ll-week .btn{min-height:36px;font-size:13px;padding:5px 9px}

.ll-week .btn[aria-pressed=true]{border-color:var(--primary-color,#03a9f4);background:color-mix(in srgb,var(--primary-color,#03a9f4) 18%,transparent);font-weight:700;box-shadow:inset 0 -2px var(--primary-color,#03a9f4)}
.ll-week .hint{margin:0}
.ll-copy-days{border:1px solid var(--lightlayer-line);border-radius:10px;margin:12px 0;padding:8px;min-width:0}
.ll-copy-days>div{display:grid;grid-template-columns:repeat(auto-fit,minmax(78px,1fr));gap:4px}
.ll-copy-days label{display:flex;align-items:center;gap:4px;min-height:40px;padding:0 6px;border-radius:8px;cursor:pointer}
.ll-copy-days label:has(:checked){background:color-mix(in srgb,var(--primary-color,#03a9f4) 18%,transparent)}
.ll-copy-days label:has(:disabled){opacity:.5;cursor:default}
.ll-chart:empty{display:none}
.ll-chart,.ll-fades{margin:18px 0 22px;min-width:0}
.ll-tracks,.ll-fades>div{position:relative;margin:0 12px;min-width:0}
.ll-plot-label,.ll-ticks{display:flex;align-items:center;justify-content:space-between;font-size:12px;color:var(--secondary-text-color,#90959d);font-variant-numeric:tabular-nums}
.ll-plot-label b{color:var(--primary-text-color);font-size:14px}
.ll-tracks section{padding-top:10px}
.ll-plot{position:relative;height:112px;margin:17px 0 14px;cursor:crosshair;--curve:#e8a12c;background:linear-gradient(to right,var(--lightlayer-line) 1px,transparent 1px) 0 0/25% 100%,linear-gradient(to top,var(--lightlayer-line) 1px,transparent 1px) 0 0/100% 50%;border:1px solid var(--lightlayer-line);border-radius:4px}
.ll-plot[data-track=kelvin],.ll-fades .ll-plot{--curve:var(--primary-color,#0c979a)}
.ll-plot{background-color:#171c24}
.ll-fill{position:absolute;inset:0;pointer-events:none;border-radius:3px;opacity:.88}
.ll-tracks .ll-plot[data-track=rgb]{height:38px;--curve:#fff}
.ll-tracks [data-track=rgb] .ll-fill{opacity:1}
.ll-tracks [data-track=rgb] .ll-node:after{background:#242730;box-shadow:0 0 0 1px #0008}
.ll-point-editor input[type=color]{width:68px;height:40px;padding:3px;cursor:pointer}
.ll-plot svg{position:relative;width:100%;height:100%;overflow:visible;display:block;pointer-events:none}
.ll-plot path{stroke:var(--curve);stroke-width:2.5;stroke-linejoin:round;vector-effect:non-scaling-stroke;fill:none}
.ll-plot .ll-node{position:absolute;width:24px;height:24px;min-height:0;min-width:0;border:0;padding:0;transform:translate(-50%,50%);background:transparent;cursor:grab;touch-action:none;display:grid;place-items:center}
.ll-node:after{content:"";width:10px;height:10px;border-radius:50%;border:2px solid var(--curve);background:var(--card-background-color,#20232b)}
.ll-node:is(:hover,:focus-visible,:active){z-index:2}
.ll-node:is(:hover,:focus-visible,:active):after{background:var(--curve);box-shadow:0 0 0 4px color-mix(in srgb,var(--curve) 25%,transparent)}
.ll-cursor{position:absolute;inset:30px auto 23px 0;pointer-events:none;border-left:1px dashed var(--secondary-text-color,#90959d);z-index:3}
.ll-cursor output{position:absolute;top:-25px;left:4px;white-space:nowrap;font-size:12px;padding:4px 8px;border-radius:6px;color:var(--primary-text-color);background:var(--card-background-color,#20232b);box-shadow:0 1px 5px #0004}
.ll-cursor.ll-left output{left:auto;right:4px}
.ll-fades{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:16px}
.ll-fades .ll-plot{height:74px;touch-action:none}
.ll-point-editor{color:var(--primary-text-color);background:var(--card-background-color,#20232b);padding:22px;border:1px solid var(--lightlayer-line);border-radius:16px;width:min(420px,90vw);max-height:90dvh;overflow:auto;box-sizing:border-box}
.ll-point-editor::backdrop{background:#0009}
.ll-point-editor [role=alert]{color:var(--error-color,#ed7373)}
.ll-point-editor .inline{justify-content:flex-end}

.wiring-preview{margin:12px 0 0;padding:14px;border:1px solid var(--lightlayer-line);border-radius:12px;background:var(--primary-background-color,#14171c);font-size:14px;line-height:1.45}
.wire-route{display:flex;align-items:flex-start;justify-content:space-between;max-width:530px;margin:auto;--route:var(--ll-warning-text)}
.wiring-preview strong{display:block;text-align:center;margin-bottom:12px}
.wire-node{position:relative;display:flex;flex-direction:column;align-items:center;text-align:center;gap:6px;flex:0 1 min(28%,120px);min-width:0;font-size:13px;font-weight:500;overflow-wrap:anywhere}
.wire-node svg{width:42px;height:42px;color:var(--route)}
.wire-node:last-child svg{filter:drop-shadow(0 0 6px color-mix(in srgb,var(--route) 28%,transparent))}
.wire-arrow{position:relative;flex:1;margin:21px 2px 0;border-top:2px solid var(--route)}
.wire-arrow:after{content:"";position:absolute;top:-5px;right:0;width:6px;height:6px;border:solid var(--route);border-width:2px 2px 0 0;transform:rotate(45deg)}
.wire-sequence{max-width:62ch;margin:16px auto 0;border-top:1px solid var(--lightlayer-line);padding-top:12px}
.wire-heading,.wire-sequence li{display:flex;align-items:center;gap:10px}
.wire-heading{font-weight:600}
.wire-heading .wire-node{flex:0 0 24px;--route:var(--lightlayer-accent)}
.wire-heading .wire-node svg{width:24px;height:24px}
.wire-sequence ol{padding:0;margin:10px 0 0;list-style:none}
.wire-sequence li{position:relative;align-items:flex-start;line-height:1.55}
.wire-sequence li:not(:last-child){padding-bottom:10px}
.wire-sequence li:not(:last-child):before{content:"";position:absolute;inset:26px auto 2px 11px;border-left:2px dotted var(--lightlayer-accent)}
.wire-sequence li>span{display:grid;place-items:center;flex:0 0 24px;height:24px;border-radius:50%;font-weight:700;background:color-mix(in srgb,var(--lightlayer-accent) 20%,transparent)}
.wire-sequence li b{display:block}
.wire-number{position:absolute;top:-3px;left:calc(50% + 10px);display:grid;place-items:center;width:20px;height:20px;border-radius:50%;background:var(--lightlayer-accent);color:var(--text-primary-color,#10161e);font-weight:700;box-shadow:0 0 0 2px var(--primary-background-color,#14171c)}
.wiring-preview figcaption{max-width:62ch;margin:12px auto 0;border-top:1px solid var(--lightlayer-line);padding-top:10px}
.wiring-preview small{display:block;color:var(--lightlayer-muted);margin-top:5px}
[data-order] ol{padding:0}
[data-overview-group]>h3{display:flex;align-items:center}
.overview-grip::before{content:"⠿"}
.overview-grip{touch-action:none;cursor:grab;user-select:none;flex:none;width:32px;height:36px;border:0;border-radius:8px;font-size:21px;background:transparent;color:var(--secondary-text-color,#aaa)}
.overview-grip:is(:hover,:focus-visible){color:var(--primary-color);background:var(--divider-color)}
[data-moving]{opacity:.64;outline:1px dashed var(--primary-color)}
[data-drop-target]{outline:2px solid var(--primary-color);outline-offset:-2px;border-radius:10px}
dialog.move-options{width:min(360px,92vw)}
.move-options .quick-link{margin-top:16px}
[data-rank]{display:grid;grid-template-columns:auto minmax(0,1fr) auto auto;gap:6px;align-items:center;padding:10px 0;border-bottom:1px solid var(--divider-color);overflow-wrap:anywhere}
[data-rank] .btn{min-width:40px;padding:8px;min-height:42px}
[data-rank] [data-grip]{touch-action:none;cursor:grab;font-size:20px;user-select:none}
[data-rank].dragging{opacity:.55}
[data-drop=before]{box-shadow:inset 0 3px var(--primary-color)}
[data-drop=after]{box-shadow:inset 0 -3px var(--primary-color)}
[data-rank]>div{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:5px;font-size:13px}
[data-rank] span{border-radius:8px;padding:4px 8px;border:1px solid var(--divider-color);max-width:100%}
[data-rank] .owned{background:color-mix(in srgb,var(--primary-color) 14%,transparent)}
[data-rank] .yielded{color:var(--secondary-text-color);border-style:dashed}
.inventory-grid{display:grid;grid-template-columns:minmax(180px,1.8fr) minmax(120px,1.25fr) minmax(106px,.85fr) minmax(110px,.9fr) auto;gap:14px;align-items:center;padding:11px 0}.inventory-heading{color:var(--lightlayer-muted);font-size:12px;border-bottom:1px solid var(--lightlayer-line)}.inventory-row{border-bottom:1px solid var(--lightlayer-line)}.inventory-row:last-child{border-bottom:0}.inventory-row>div{min-width:0;overflow-wrap:anywhere}.inventory-status{font-size:13px;font-weight:600}.inventory-ok{color:var(--success-color,#65a765)}.inventory-review{color:var(--warning-color,#e4ad55)}.inventory-mobile-label{display:none}.inventory-row>.btn{justify-self:end;white-space:nowrap}@media(max-width:900px){.inventory-heading{display:none}.inventory-grid.inventory-row{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 14px;padding:12px 0}.inventory-row>div:first-child{grid-column:1/-1}.inventory-mobile-label{display:block;color:var(--secondary-text-color);font-size:11px}.inventory-row>.btn{justify-self:start}}
.inventory-controls{display:flex;align-items:center;justify-content:flex-end;gap:8px}.inventory-menu{position:relative}.inventory-menu>summary{list-style:none;display:flex;align-items:center;justify-content:center;min-width:36px;font-size:20px;line-height:1;cursor:pointer}.inventory-menu>summary::-webkit-details-marker{display:none}.inventory-menu>div{position:absolute;z-index:5;right:0;top:calc(100% + 4px);min-width:175px;background:var(--card-background-color,#20232b);border:1px solid var(--lightlayer-line);border-radius:8px;padding:4px;box-shadow:0 6px 16px #0005}.inventory-menu>div>button{display:block;width:100%;text-align:left;background:none;border:0;color:inherit;padding:9px 10px;border-radius:4px;white-space:nowrap}.inventory-menu>div>button:hover,.inventory-menu>div>button:focus-visible{background:var(--secondary-background-color,#333845)}@media(max-width:900px){.inventory-controls{grid-column:1/-1;justify-content:flex-end}}

:host{display:block;color:var(--primary-text-color,#e4e6ed);background:var(--primary-background-color,#14161b);height:100%;font-family:Roboto,Arial,sans-serif;box-sizing:border-box}
*{box-sizing:border-box}button,input,select{font:inherit}button{cursor:pointer}button:disabled{opacity:.5;cursor:default}
.shell{height:100%;display:flex;flex-direction:column;min-height:0}.topbar{padding:16px 24px;min-height:70px;display:flex;align-items:center;gap:14px;background:var(--card-background-color,#20232b);border-bottom:1px solid var(--divider-color,#343944)}
.brand{display:flex;flex-direction:column;gap:2px;flex:1}.brand b{font-size:20px;letter-spacing:-.3px}.small{color:var(--secondary-text-color,#9ba5b4);font-size:12px}.tag{border-radius:16px;background:var(--secondary-background-color,#333845);padding:4px 9px;font-size:11px}
.main{display:flex;flex:1;min-height:0}.sidebar{width:242px;flex-shrink:0;border-right:1px solid var(--divider-color,#343944);background:var(--card-background-color,#20232b);padding:18px 14px;overflow:auto}
.editor{min-width:0;flex:1;overflow:auto;padding:26px clamp(16px,3vw,40px);max-width:1600px;margin:0 auto;width:100%;scroll-padding-block:16px 88px}
.side-head{display:flex;align-items:center;justify-content:space-between;font-size:12px;text-transform:uppercase;letter-spacing:1.1px;color:var(--secondary-text-color,#a1a1b3);margin:13px 10px 12px}
.zone-button{display:block;width:100%;border:1px solid transparent;text-align:left;background:transparent;color:inherit;padding:12px;border-radius:12px;margin:4px 0}
.zone-button:hover{background:var(--secondary-background-color,#313641)}.zone-button.active{border-color:var(--primary-color,#58a7f9);background:var(--secondary-background-color,#313641)}
.zone-button strong{display:block;font-size:14px;margin-bottom:3px}.zone-button span{font-size:11px;color:var(--secondary-text-color,#a1a1b3)}
.btn{border:1px solid var(--divider-color,#505663);background:var(--secondary-background-color,#303540);color:var(--primary-text-color,#fff);padding:9px 13px;border-radius:9px;min-height:37px}.btn:hover{filter:brightness(1.12)}.btn.danger{color:var(--error-color,#f06e6e)}
.inline{display:flex;align-items:center;gap:9px;flex-wrap:wrap}.grow{flex:1}.section-nav{display:flex;flex-wrap:wrap;gap:7px;margin:16px 0 23px}.tab{border:1px solid var(--divider-color,#343944);background:transparent;color:var(--secondary-text-color,#aaa);padding:9px 13px;border-radius:24px}
.page-title{display:flex;align-items:start;gap:18px;justify-content:space-between}
.page-title h1{font-size:28px;letter-spacing:-.6px;margin:0 0 6px}.page-title p{margin:0;color:var(--secondary-text-color,#aaa);line-height:1.4}
.card{background:var(--card-background-color,#20232b);border:1px solid var(--divider-color,#343944);border-radius:15px;padding:22px;margin-bottom:17px}
.card h2{margin:0 0 8px;font-size:17px}.card h3{margin:12px 0;font-size:15px}.hint{font-size:13px;color:var(--secondary-text-color,#abb2c0);margin:5px 0 14px;line-height:1.5}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px}
.field{min-width:0;display:flex;flex-direction:column;gap:7px}.field label{font-size:12px;color:var(--secondary-text-color,#b6becb);font-weight:600}
.field input:not([type=checkbox]),.field select{background:var(--primary-background-color,#161920);color:var(--primary-text-color,#eee);border:1px solid var(--divider-color,#4b515d);border-radius:9px;width:100%;padding:10px 12px;min-height:40px}
.field input[type=checkbox]{width:19px;height:19px;accent-color:var(--primary-color,#3585db)}.field.check{display:flex;flex-direction:row;align-items:center;margin-top:12px}
.row{display:flex;align-items:center;gap:10px;justify-content:space-between;padding:11px;border-bottom:1px solid var(--divider-color,#31353b)}.row:last-child{border-bottom:0}.row .meta{font-size:11px;color:var(--secondary-text-color,#aaa);margin-top:4px}
.empty{color:var(--secondary-text-color,#aaa);border:1px dashed var(--divider-color,#555);border-radius:12px;padding:22px;text-align:center}
.alert{padding:12px 16px;border-radius:10px;margin-bottom:16px;background:var(--secondary-background-color,#30343b);font-size:13px;line-height:1.5}
.alert.error{border:1px solid var(--error-color,#d66)}.alert.success{border:1px solid var(--success-color,#65a985)}
.metric{border:1px solid var(--divider-color,#4a4b53);padding:13px;border-radius:10px}.metric b{display:block;font-size:20px;margin-top:6px}
.bar{position:sticky;bottom:0;background:var(--card-background-color,#20232b);border:1px solid var(--divider-color,#343944);border-radius:12px;padding:12px 15px;display:flex;align-items:center;gap:12px;box-shadow:0 -4px 16px #0002;margin-top:20px;z-index:2}
pre{font:12px ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6;background:var(--primary-background-color,#161920);padding:12px;border-radius:9px}
.list-add{display:flex;align-items:flex-end;gap:9px;margin:14px 0}.list-add select{flex:1;min-width:0;background:var(--primary-background-color,#161920);color:inherit;border:1px solid var(--divider-color,#4a4b53);border-radius:9px;padding:10px}
.tuning{display:grid;grid-template-columns:repeat(3,minmax(85px,1fr));gap:8px;margin:8px 0 4px}.tuning .field input{min-height:34px!important;padding:7px!important}
.workflow{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.workflow>div{flex:1;min-width:100px;border-radius:12px;border:1px solid var(--divider-color,#454a55);background:var(--secondary-background-color,#292e37);padding:12px}.workflow b{display:block;color:var(--primary-color,#64aaff);font-size:12px}.workflow span:not(.chevron){display:block;font-size:12px;color:var(--secondary-text-color,#aaa);margin-top:6px}.chevron{color:var(--secondary-text-color,#aaa)}
.grid.cols2{grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}.grid.cols3{grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}.stats{grid-template-columns:repeat(auto-fit,minmax(140px,1fr))}
.zone-checks{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin-bottom:12px}.zone-check{display:flex;align-items:center;gap:10px;border:1px solid var(--divider-color,#48505a);border-radius:11px;padding:12px;cursor:pointer}.zone-check input{width:18px;height:18px;accent-color:var(--primary-color,#3585db)}.zone-check small{font-size:11px;color:var(--secondary-text-color,#aaa);display:block;margin-top:3px}.step{display:flex;gap:14px;padding:18px 0;border-bottom:1px solid var(--divider-color,#454a55)}.step:last-of-type{border-bottom:0}.step>div:last-child{flex:1;min-width:0}.step h3{margin:0 0 12px}.step-dot{display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;width:30px;height:30px;border-radius:50%;background:var(--primary-color,#387fcd);color:white;font-weight:700}
/* Entity visibility */
.visibility-row[hidden]{display:none}.visibility-row{gap:16px;flex-wrap:wrap}.visibility-row .grow{min-width:180px;overflow-wrap:anywhere}.vis-status{min-width:135px}.vis-choice{min-width:160px}.visibility-row .tag{display:inline-block}@media(max-width:600px){.visibility-row .grow{flex-basis:100%}.vis-choice{flex:1;min-width:125px}}
/* One-page light configuration and controller management */
.eyebrow{font-size:11px;font-weight:800;letter-spacing:1.3px;color:var(--primary-color,#58a7f9)}
.zone-hero{margin-bottom:20px}.zone-hero h1{margin-top:5px}
.flow-summary{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:16px}
.flow-summary span{flex:1;background:var(--card-background-color,#20232b);border:1px solid var(--divider-color,#454a55);padding:16px;border-radius:12px;font-size:12px;color:var(--secondary-text-color,#aaa);min-width:170px}
.flow-summary b{display:block;color:var(--primary-text-color,#fff);font-size:15px;margin-top:4px}.flow-summary i{font-style:normal;color:var(--secondary-text-color,#aaa)}
.jumpbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 23px}.jumpbar b{font-size:12px;margin-right:5px}.jumpbar .btn{min-height:32px;padding:7px 12px}
.stage{display:block;background:var(--card-background-color,#20232b);border:1px solid var(--divider-color,#343944);border-radius:16px;padding:24px;margin-bottom:18px;scroll-margin-top:70px}
.stage .card{background:transparent;border:0;border-top:1px solid var(--divider-color,#343944);border-radius:0;padding:16px 0 0;margin:16px 0 0}
.stage .card:first-of-type{border-top:0;padding-top:0;margin-top:0}
.stage-top{display:flex;align-items:flex-start;gap:14px}.stage-top h2{margin:0 0 4px;font-size:18px}.stage-number{display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;width:31px;height:31px;border-radius:10px;background:var(--primary-color,#3585db);color:white;font-weight:800;font-size:13px}
.stage>.grid,.stage>.card{margin-top:15px}.stage>.stage-top+.card{margin-top:12px}
.stage summary{display:flex;align-items:center;gap:14px;cursor:pointer;list-style:none;font-weight:700;font-size:17px}.stage summary::-webkit-details-marker{display:none}
.stage summary span small{display:block;font-size:12px;font-weight:400;color:var(--secondary-text-color,#aaa);margin-top:5px;line-height:1.5}.stage[open] .stage-body{margin-top:18px}
.controller-card code{font-size:11px;overflow-wrap:anywhere}.controller-card .row{padding-left:0;padding-right:0}.backup-actions{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px;margin-top:12px}.backup-action{min-width:0;display:flex;flex-direction:column;align-items:flex-start;padding:16px;border:1px solid var(--lightlayer-line);border-radius:11px}.backup-action h3{margin:0 0 6px}.backup-action .hint{flex:1}.backup-note{margin:14px 0 0;line-height:1.5}.maintenance-row{flex-wrap:wrap}.maintenance-row .grow{min-width:0;overflow-wrap:anywhere}.maintenance-row code{font-size:11px;overflow-wrap:anywhere}
/* Friendly input and output selection */
.input-item,.target-item{border:1px solid var(--divider-color,#424955);border-radius:11px;padding:12px;margin:9px 0;background:var(--primary-background-color,#181c24)}
.input-item,.target-main{display:flex;align-items:center;gap:12px}.input-item .meta,.target-main .meta{font-size:11px;color:var(--secondary-text-color,#aaa);margin-top:4px}

.grid.cols2.switch-layout:has(> .switch-discovery:not([open])){grid-template-columns:minmax(0,1fr)}
.stage .grid.cols2.switch-layout>.switch-discovery{border:1px solid var(--lightlayer-line);border-radius:11px;padding:12px;min-width:0}
.switch-discovery>summary{display:flex;align-items:center;justify-content:space-between;gap:12px;list-style:none;font-weight:650;font-size:15px;cursor:pointer;min-height:28px}
.switch-discovery>summary::-webkit-details-marker{display:none}.switch-discovery>summary:after{content:'+';font-size:20px;color:var(--lightlayer-accent);line-height:1}.switch-discovery[open]>summary:after{content:'−'}
/* Single setup path, with source confidence and learning separated from diagnostics. */
.setup-mapping{display:grid;gap:12px;margin:12px 0 16px}
.setup-mapping h3,.setup-mapping p.hint{margin:0}
.setup-mapping>.btn{justify-self:start}
.setup-choice{border:1px solid var(--lightlayer-line);border-radius:11px;padding:13px;background:var(--primary-background-color,#181818);display:grid;gap:7px;overflow-wrap:anywhere}
.setup-choice.setup-recommended{border-color:var(--lightlayer-accent);border-left-width:3px}
.setup-choice>.row{padding:0 0 5px;border-bottom:0;align-items:flex-start;flex-wrap:wrap}
.setup-choice .tag{font-size:11px;white-space:normal}
.setup-choice p{margin:3px 0}
.setup-learn{display:flex;align-items:center;gap:12px;flex-wrap:wrap;border-top:1px solid var(--lightlayer-line);padding-top:13px;margin-top:3px}
.setup-learn .grow{min-width:min(220px,100%)}
.setup-learn .hint{margin:4px 0 0}
.binding-warning{margin:0 0 12px}.binding-warning .hint{margin:5px 0}
.binding-issue{border:1px solid var(--lightlayer-line);border-radius:11px;padding:12px;min-width:0;overflow-wrap:anywhere}
.binding-issue>.row{padding:0 0 8px;align-items:flex-start;flex-wrap:wrap;border-bottom:0}
.binding-problem{color:var(--warning-color,#e4b25c)}.binding-issue .field{margin-top:8px}
.binding-review-dialog .import-footer{gap:8px;flex-wrap:wrap;justify-content:flex-end}
.input-learning-dialog .import-body>.card{margin:0 0 12px;padding:0;border:0;background:transparent}
.input-learning-dialog .import-body>.callout{margin:0 0 12px}
.input-learning-dialog .import-body>.setup-choice{margin-bottom:10px}
.input-learning-dialog .test-status{margin:10px 0 0;overflow-wrap:anywhere}
.input-learning-dialog .import-footer{justify-content:flex-end}
@media(max-width:480px){.setup-mapping>.btn,.setup-learn>.btn{width:100%}.setup-learn .grow{flex-basis:100%}}
.switch-discovery[open]>summary{margin-bottom:8px}.switch-test-active{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.input-group{border:1px solid var(--lightlayer-line);border-radius:11px;padding:12px;margin:9px 0;background:var(--primary-background-color,#181c24);min-width:0}
.input-group-header{display:flex;align-items:center;gap:10px;overflow-wrap:anywhere}
.input-group .meta{font-size:12px;color:var(--lightlayer-muted);margin-top:3px}
.input-actions-list{margin-top:8px}.input-action-row{display:flex;align-items:center;gap:10px;padding:8px 0;border-top:1px solid var(--lightlayer-line);min-width:0}
.gesture-assignment+.gesture-assignment{margin-top:8px;padding-top:8px;border-top:1px solid var(--lightlayer-line)}.gesture-assignment .quick-link,.gesture-assignment .btn{margin-top:4px}
.input-action-row .grow{min-width:0;overflow-wrap:anywhere}.input-action-row .btn{flex-shrink:0}
.input-group-settings{border-top:1px solid var(--lightlayer-line);padding-top:8px}.input-group-settings>.minor-details{margin-top:4px}

.converter-actions{display:flex;flex-wrap:wrap;gap:4px 6px;margin:6px 0;align-items:center}.converter-actions code{padding:3px 6px;border:1px solid var(--lightlayer-line);border-radius:5px;font-size:11px;overflow-wrap:anywhere;max-width:100%}.converter-actions details{flex-basis:100%}.converter-library .row .grow{min-width:0}.recipe-update-notice{border-left:3px solid var(--lightlayer-accent);margin-bottom:14px}.recipe-update-review{border-left:3px solid var(--lightlayer-accent);margin-bottom:14px}.recipe-update-row{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 10px;padding:10px 0;border-top:1px solid var(--lightlayer-line);overflow-wrap:anywhere}.recipe-update-row label{display:flex;align-items:center;gap:8px;min-width:0}.recipe-update-row input{width:18px;height:18px;accent-color:var(--lightlayer-accent);flex-shrink:0}.recipe-update-row>.meta{grid-column:1/-1;margin-left:26px}.recipe-update-review>.inline{margin-top:8px;flex-wrap:wrap}
.channel-index{width:26px;height:26px;flex-shrink:0;border-radius:8px;display:grid;place-items:center;background:var(--secondary-background-color,#343b48);font-size:12px;font-weight:700}
.behavior-card{margin-top:12px}.behavior-card>summary{cursor:pointer;display:flex;align-items:center;justify-content:space-between;padding:5px 0;gap:12px;font-size:15px}.behavior-card>summary small{font-weight:400;color:var(--lightlayer-muted);font-size:12px}.behavior-card[open]>summary{margin-bottom:14px;border-bottom:1px solid var(--lightlayer-line);padding-bottom:12px}.behavior-card>.grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));align-items:start}.behavior-card .check{align-self:start;margin-top:24px}.behavior-card .rule-head{margin-bottom:10px}.behavior-card .rule-head .grow{min-width:100px}.minor-details{padding:10px 0;margin-top:10px}.minor-details summary{cursor:pointer;color:var(--primary-color,#64aaff);font-size:12px;font-weight:600;list-style:revert}.minor-details .tuning{margin-top:13px}
.test-status{margin-top:14px;padding:12px;background:var(--primary-background-color,#181c24);border-radius:9px;font-size:12px;color:var(--secondary-text-color,#aaa)}
.live-dot{display:inline-block;width:8px;height:8px;background:#67c897;border-radius:50%;margin-right:5px}
@media (max-width:760px){.sidebar{border-right:0;border-bottom:1px solid var(--divider-color,#333)}.card{padding:15px}.tuning{grid-template-columns:1fr 1fr}}
[hidden]{display:none!important}
/* Alpha 10 — hierarchy, connection maps and searchable entity pickers */
:host{--ll-warning-text:color-mix(in srgb,var(--warning-color,#d97706) 45%,var(--primary-text-color,#e4e6ed));--lightlayer-accent:var(--primary-color,#58a7f9);--lightlayer-line:var(--divider-color,#454a55);--lightlayer-muted:var(--secondary-text-color,#9ba5b4)}
.brand:before{content:none}.page-title{margin-bottom:20px}.card,.stage{box-shadow:0 2px 8px #0000000a}.card h2{letter-spacing:-.2px}.metric{background:var(--card-background-color,#20232b);padding:17px;border-radius:13px;font-size:12px;color:var(--lightlayer-muted)}.metric b{font-size:25px;color:var(--primary-text-color,#fff)}.btn.primary{font-weight:600}.btn:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--lightlayer-accent);outline-offset:2px}.zone-button.active{border-left:3px solid var(--lightlayer-accent)}.grid.cols2{grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr))}.grid.cols3,.grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr))}.stats{grid-template-columns:repeat(auto-fit,minmax(130px,1fr))}.list-add>.picker{flex:1;min-width:0}.list-add>.btn{flex-shrink:0;margin-bottom:21px}
.picker{display:flex;flex-direction:column;gap:6px;min-width:0}.picker-tools{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,120px),1fr));gap:5px}.picker-tools input,.picker-tools select,.picker>select{width:100%;min-width:0;min-height:35px;padding:7px 9px!important;border:1px solid var(--lightlayer-line);border-radius:8px;background:var(--primary-background-color,#181c24);color:inherit}.picker-tools input{grid-column:1/-1}.picker-tools select{font-size:12px}.picker .pick-count{font-size:11px;color:var(--lightlayer-muted);min-height:14px}.picker>select{font-size:13px}.picker-tools input::placeholder{color:var(--lightlayer-muted)}
.connection{display:grid;grid-template-columns:minmax(0,1.15fr) 22px minmax(0,1fr) 22px minmax(0,1.15fr);align-items:stretch;gap:7px;margin:10px 0}.connection .node{min-width:0;border:1px solid var(--lightlayer-line);border-radius:11px;padding:12px;background:var(--primary-background-color,#181c24);overflow-wrap:anywhere}.node .node-label{font-size:10px;text-transform:uppercase;letter-spacing:1px;color:var(--lightlayer-muted);font-weight:700;display:block;margin-bottom:8px}.graph-jump{text-align:left;color:inherit;font:inherit;cursor:pointer;width:100%;transition:background .15s,box-shadow .15s}.graph-jump:hover,.graph-jump:focus-visible{background:var(--secondary-background-color,#292e37);outline:2px solid var(--lightlayer-accent);outline-offset:2px}.graph-jump .node-label span{float:right}.card[id]{scroll-margin-top:76px}.jump-highlight{animation:lightlayer-jump 1.8s ease-out}@keyframes lightlayer-jump{0%,30%{outline:2px solid var(--lightlayer-accent);outline-offset:3px}100%{outline:2px solid transparent;outline-offset:3px}}.node.trigger{border-top:3px solid #6098d9}.node.action{border-top:3px solid #b09bd9}.node.target{border-top:3px solid #7dbb9c}.node b{font-size:13px;line-height:1.35;display:block}.node small{font-size:11px;line-height:1.4;color:var(--lightlayer-muted);display:block;margin-top:5px}.node .entity-pill{margin-top:7px}.edge{align-self:center;text-align:center;color:var(--lightlayer-muted);font-size:20px}.entity-pill{display:block;border:1px solid var(--lightlayer-line);border-radius:7px;padding:6px 8px;margin:5px 0;font-size:12px;line-height:1.4;overflow-wrap:anywhere}.entity-pill small{font-size:10px;margin:2px 0 0}.state-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#a1a1aa;margin-right:6px}.state-dot.on{background:#e5b35e}.state-dot.unavailable,.state-dot.unknown{background:#d77d7d}.zone-card{margin:0;padding:17px}.zone-card .zone-top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}.zone-card h2{font-size:17px;overflow-wrap:anywhere}.zone-card .connection{margin:12px 0 0}.zone-card .node{padding:9px}.zone-card .node-label{font-size:9px}.zone-card .connection{gap:4px}.zone-card .node b{font-size:12px}.section-title{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:26px 0 12px}.section-title h2{font-size:17px;margin:0}.status-line{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.chip{font-size:11px;border:1px solid var(--lightlayer-line);border-radius:20px;padding:4px 8px;color:var(--lightlayer-muted)}.chip.warn{color:var(--error-color,#e17f7f)}.rule-card{border:1px solid var(--lightlayer-line);border-radius:12px;padding:14px;margin:12px 0}.rule-card.disabled{opacity:.62}.rule-card .rule-head{display:flex;gap:8px;align-items:center;justify-content:space-between}.rule-card .rule-head b{overflow-wrap:anywhere}.overview-grouping{display:flex;align-items:center;gap:8px;max-width:100%;font-size:13px}
.overview-grouping select{flex:auto}
[data-overview-group]>h3{margin:8px 0 0}
[data-overview-toggle]{display:flex;align-items:center;gap:12px;width:100%;min-height:44px;background:transparent;color:inherit;font:inherit;text-align:start;padding:6px;border:0;cursor:pointer;overflow-wrap:anywhere}
[data-overview-toggle]::before{content:"";flex:none;width:7px;height:7px;border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(-45deg)}
[data-overview-toggle][aria-expanded=true]::before{transform:rotate(45deg)}
[data-overview-toggle]:hover{color:var(--primary-color)}
[data-overview-group]>.zone-cards[hidden],[data-overview-group][hidden]{display:none}
.filterbar{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.filterbar input,.filterbar select{background:var(--primary-background-color,#181c24);color:inherit;border:1px solid var(--lightlayer-line);border-radius:9px;padding:9px;min-width:0}.filterbar input{flex:2 1 200px;min-width:min(100%,160px)}
.filterbar>select{flex:1 1 132px;min-width:min(100%,128px);max-width:230px}
.filterbar .overview-grouping{flex:1 1 190px}
.filterbar .overview-grouping select{min-width:min(100%,100px)}
@media(max-width:650px){
  .filterbar>input{flex-basis:100%;font-size:16px}
  .filterbar :is(select,input){min-height:44px}
  .filterbar .overview-grouping{flex-basis:100%}
}.callout{border-left:3px solid var(--lightlayer-accent);padding:10px 13px;background:var(--secondary-background-color,#292e37);border-radius:0 8px 8px 0;font-size:12px;line-height:1.5;margin:12px 0}.stage summary:after{content:'＋';margin-left:auto;color:var(--lightlayer-muted)}.stage[open] summary:after{content:'−'}.jumpbar{position:sticky;top:0;background:var(--primary-background-color,#14161b);padding:8px 0;z-index:1}.template-bar{display:flex;gap:7px;flex-wrap:wrap;margin:10px 0}.template-bar .btn{font-size:12px}.flow-summary{display:none}.quick-link{color:var(--lightlayer-accent);border:0;background:transparent;padding:3px 0;font-size:12px;text-align:left}.quick-link:hover{text-decoration:underline}.stage>.stage-top .hint{margin-bottom:8px}.list-add .picker-tools{grid-template-columns:repeat(auto-fit,minmax(min(100%,100px),1fr))}
@media(max-width:850px){.connection,.zone-card .connection{grid-template-columns:1fr;gap:4px}.edge{transform:rotate(90deg);height:18px}.zone-card .node{padding:10px}.main{flex-direction:column}.editor{padding:16px}.page-title h1{font-size:23px}.stage{padding:16px}.grid,.grid.cols2,.grid.cols3{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.list-add{flex-wrap:wrap}.list-add>.picker{flex-basis:100%}.list-add>.btn{margin-bottom:0}.jumpbar{position:static}.stage{scroll-margin-top:12px}.filterbar select{max-width:none}.bar{flex-wrap:wrap}}


.mode-control{display:flex;align-items:center;gap:8px}.mode-control select{width:auto;min-width:100px;border:1px solid var(--lightlayer-line);border-radius:8px;padding:8px;background:var(--primary-background-color,#181c24);color:inherit}.map-head{display:grid;grid-template-columns:1fr 1fr 1fr 1.2fr;gap:12px;padding:8px 0;color:var(--lightlayer-muted);font-size:11px;text-transform:uppercase;letter-spacing:.8px}.map-route{display:grid;grid-template-columns:minmax(0,1fr) 16px minmax(0,1fr) 16px minmax(0,1fr) 16px minmax(0,1.2fr);gap:7px;align-items:center;padding:12px 0;border-top:1px solid var(--lightlayer-line)}.map-node,.map-step{display:block;width:100%;text-align:left;padding:10px;border:1px solid var(--lightlayer-line);border-radius:9px;color:inherit;background:var(--primary-background-color,#181c24);overflow-wrap:anywhere;min-width:0}.map-node{margin:4px 0}.map-node b,.map-step b{font-size:12px;line-height:1.35}.map-node small,.map-step small,.activity-row small,.timeline-row small,.simulation .row small{display:block;color:var(--lightlayer-muted);font-size:11px;margin-top:3px;overflow-wrap:anywhere}.map-node.focused{border-color:var(--lightlayer-accent);outline:1px solid var(--lightlayer-accent)}.map-node:hover{border-color:var(--lightlayer-accent)}.map-arrow{color:var(--lightlayer-muted);text-align:center}.map-step{border-left:3px solid #b09bd9}.map-disabled{opacity:.55}.activity-row{display:flex;align-items:flex-start;gap:12px;border-top:1px solid var(--lightlayer-line);padding:12px 0;overflow-wrap:anywhere}.activity-time{min-width:145px;font-size:12px}.activity-mark{width:9px;height:9px;border-radius:50%;background:#79ba9a;margin-top:5px;flex-shrink:0}.activity-mark.problem{background:#e5ae70}.timeline{display:flex;flex-direction:column;gap:9px}.timeline-axis{display:flex;justify-content:space-between;font-size:10px;color:var(--lightlayer-muted);margin-left:43%}.timeline-row{display:grid;grid-template-columns:40% 1fr;gap:10px;align-items:center;font-size:12px;overflow-wrap:anywhere}.timeline-track{height:20px;position:relative;background:var(--secondary-background-color,#303540);border-radius:5px;overflow:hidden;background-image:linear-gradient(to right,transparent 49.7%,var(--lightlayer-line) 50%,transparent 50.3%)}.timeline-bar{position:absolute;height:12px;top:4px;border-radius:4px;background:var(--lightlayer-accent);min-width:3px}.timeline-bar.relay{background:#7dbb9c}.simulation .row{gap:10px}.simulation .row>div{min-width:0;overflow-wrap:anywhere}@media(max-width:850px){.map-head{display:none}.map-route{grid-template-columns:1fr;gap:3px}.map-arrow{transform:rotate(90deg)}.mode-control .eyebrow{display:none}.mode-control select{min-width:75px}.topbar{flex-wrap:wrap}.activity-row{flex-wrap:wrap}.activity-time{min-width:100px}.activity-row .grow{min-width:150px}.timeline-row{grid-template-columns:43% 1fr}}


/* Alpha 17: aligned behavior cards and anchored add menu */
.editor{scroll-padding-top:72px;scroll-padding-bottom:92px}.stage .grid.cols2>.card{margin:0;padding:0;border:0;min-width:0}.stage .grid.cols2{align-items:start}
.behavior-stage-head{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;margin-bottom:16px}.behavior-stage-head .stage-top{flex:1;min-width:0}.behavior-stage-head .hint{margin-bottom:0}.behavior-add{position:relative;flex-shrink:0}.behavior-add .btn{display:flex;align-items:center;gap:9px;white-space:nowrap}.behavior-menu{position:absolute;top:calc(100% + 7px);right:0;width:280px;max-width:calc(100vw - 48px);padding:5px;border:1px solid var(--lightlayer-line);background:var(--card-background-color,#20232b);border-radius:11px;box-shadow:0 12px 32px #0005;z-index:5}.behavior-menu.above{top:auto;bottom:calc(100% + 7px)}.behavior-menu button{display:flex;align-items:center;text-align:left;width:100%;gap:10px;padding:9px 10px;border:0;border-radius:7px;background:transparent;color:inherit;min-height:44px}.behavior-menu button:not(:disabled):hover,.behavior-menu button:focus-visible{background:var(--secondary-background-color,#303540);outline:2px solid var(--lightlayer-accent);outline-offset:-2px}.behavior-menu b,.behavior-menu small{display:block}.behavior-menu b{font-size:13px;font-weight:600}.behavior-menu small{font-size:11px;color:var(--lightlayer-muted);line-height:1.35;margin-top:3px}.behavior-menu .menu-symbol{display:grid;place-items:center;flex-shrink:0;width:28px;height:28px;border-radius:7px;background:var(--secondary-background-color,#303540);font-size:16px}.behavior-list{display:grid;gap:9px}.stage .behavior-list>.behavior-card{border:1px solid var(--lightlayer-line);border-radius:11px;background:var(--primary-background-color,#181c24);padding:0 16px;margin:0;min-width:0;box-shadow:none}.behavior-list>.behavior-card>summary:after{content:none}.behavior-list>.behavior-card>summary{display:grid;grid-template-columns: minmax(0,1fr) auto 12px;gap:12px;min-height:64px;align-items:center;padding:11px 0;margin:0;border:0;list-style:none}.behavior-summary-text{display:flex;flex-direction:column;min-width:0;gap:4px}.behavior-summary-text .behavior-kind{font-size:10px;font-weight:700;letter-spacing:1px;color:var(--lightlayer-muted)}.behavior-summary-text .behavior-name{font-size:14px;font-weight:600;overflow-wrap:anywhere;line-height:1.3}.behavior-summary-status{white-space:nowrap;font-size:12px;color:var(--lightlayer-muted);font-weight:500}.behavior-summary-status.enabled{color:var(--success-color,#65a985)}.behavior-chevron{width:7px;height:7px;border-right:1.5px solid var(--lightlayer-muted);border-bottom:1.5px solid var(--lightlayer-muted);transform:rotate(45deg);justify-self:center;transition:transform .15s}.behavior-card[open]>summary .behavior-chevron{transform:rotate(225deg)}.behavior-list>.behavior-card[open]{padding-bottom:16px}.behavior-list>.behavior-card[open]>summary{border-bottom:1px solid var(--lightlayer-line);margin-bottom:16px}.behavior-list .behavior-card>.grid,.behavior-section>.grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));align-items:start;gap:14px}.behavior-list .behavior-card .check{min-height:40px;margin-top:20px;align-items:center}.behavior-list .behavior-card>h3,.behavior-section>h3{margin:20px 0 12px;font-size:14px}.behavior-tools{display:flex;justify-content:flex-end;align-items:center;gap:6px;margin-bottom:12px;flex-wrap:wrap}.behavior-tools .btn{min-height:32px;padding:6px 10px;font-size:12px}.behavior-section{padding:14px 0;border-top:1px solid var(--lightlayer-line);scroll-margin-top:16px}.behavior-section>h3{margin-top:0}.behavior-section .card{padding:12px 0 0;margin:12px 0 0}.behavior-section .grid.cols2>.card{margin:0;padding:0;border:0;min-width:0}.behavior-list .motion-tuning{margin-top:16px}.behavior-list .field{min-width:0}.behavior-list .field label{line-height:1.35;min-height:16px}.behavior-list .field input:not([type=checkbox]),.behavior-list .field select{background:var(--card-background-color,#20232b)}.behavior-list .picker-tools{grid-template-columns:repeat(2,minmax(0,1fr))}.behavior-list .picker-tools select{font-size:11px}.behavior-list .field.check{flex-wrap:wrap}.behavior-list .rule-head{margin:0}.behavior-stage-head .stage-top h2{margin-bottom:5px}@media(max-width:600px){.behavior-stage-head{flex-wrap:wrap}.behavior-stage-head .stage-top{flex-basis:100%}.behavior-add{margin-left:auto}.stage .behavior-list>.behavior-card{padding-left:12px;padding-right:12px}.behavior-list>.behavior-card>summary{gap:8px}.behavior-list .behavior-card .check{margin-top:0}.behavior-menu{max-height:min(350px,60vh);overflow:auto}.stage .grid,.stage .grid.cols2{grid-template-columns:1fr}.behavior-list .picker-tools{grid-template-columns:repeat(2,minmax(0,1fr))}}


/* Alpha 26: live overview, stable editor, compact status hierarchy */
.live-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:20px 0}.live-metric{display:flex;flex-direction:column;gap:6px;min-width:0;text-align:left;background:var(--card-background-color,#20232b);color:inherit;border:1px solid var(--lightlayer-line);border-radius:12px;padding:14px;cursor:pointer}.live-metric b{font-size:26px;font-variant-numeric:tabular-nums;line-height:1}.live-metric span{font-size:12px;color:var(--lightlayer-muted)}.live-metric[aria-pressed=true]{border-color:var(--lightlayer-accent);outline:1px solid var(--lightlayer-accent)}.live-metric[data-live-filter=on] b{color:var(--primary-text-color);text-decoration:underline;text-decoration-color:var(--state-light-active-color,#b17c13);text-underline-offset:4px}.live-metric[data-live-filter=active] b{color:var(--lightlayer-accent)}.live-metric[data-live-filter=problem] b{color:var(--error-color,#dc7777)}
.zone-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,340px),1fr));grid-auto-rows:auto;align-items:stretch;gap:12px}.zone-card[hidden]{display:none!important}.zone-card{border-left:3px solid var(--lightlayer-line);padding:16px;min-width:0}.zone-card[data-live-tone=on]{border-left-color:var(--state-light-active-color,#b17c13)}.zone-card[data-live-tone=active]{border-left-color:var(--lightlayer-accent)}.zone-card[data-live-tone=problem]{border-left-color:var(--error-color,#dc7777)}.zone-card .zone-top{align-items:center}.zone-card .zone-top h2{margin:4px 0 0}.zone-card .zone-top .btn{font-size:12px;padding:7px 10px}.live-pill{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:650;white-space:nowrap}.live-pill:before{content:'';width:8px;height:8px;border-radius:50%;background:currentColor;flex-shrink:0}.live-pill.on{color:var(--primary-text-color)}.live-pill.on:before{background:var(--state-light-active-color,#b17c13)}.live-pill.active{color:var(--lightlayer-accent)}.live-pill.problem{color:var(--error-color,#dc7777)}.live-pill.off,.live-pill.unknown{color:var(--lightlayer-muted)}.live-state-line{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin:13px 0 9px}.live-state-line strong{font-size:19px;letter-spacing:-.3px}.live-detail{font-size:12px;color:var(--lightlayer-muted);line-height:1.5;overflow-wrap:anywhere}.live-detail b{font-weight:600;color:var(--primary-text-color,#eee)}.live-detail + .live-detail{margin-top:5px}.live-activity{border-top:1px solid var(--lightlayer-line);margin-top:12px;padding-top:10px;display:grid;gap:4px;min-height:55px}.live-activity b{font-size:13px;overflow-wrap:anywhere}.live-activity small{font-size:11px;color:var(--lightlayer-muted);overflow-wrap:anywhere}.live-output-list{display:flex;flex-wrap:wrap;gap:5px;margin:10px 0}.live-output{border:1px solid var(--lightlayer-line);border-radius:7px;font-size:11px;padding:4px 7px;overflow-wrap:anywhere;max-width:100%}.live-output .state-dot{margin-right:4px}.live-connections{border-top:1px solid var(--lightlayer-line);margin-top:12px;padding-top:10px}.live-connections>summary{cursor:pointer;font-size:12px;font-weight:600;color:var(--lightlayer-muted)}.live-connections[open]{margin-bottom:5px}.live-strip{margin-bottom:16px;padding:15px 18px}.live-strip .live-state-line{margin-top:0}.live-strip .live-activity{min-height:0}.side-live{float:right;margin-left:6px}.side-live.live-pill{font-size:10px}.side-live:before{width:7px;height:7px}.live-empty[hidden]{display:none}.live-legend{font-size:12px;color:var(--lightlayer-muted);margin:10px 0}.behavior-summary-text .behavior-description{font-size:11px;color:var(--lightlayer-muted);line-height:1.4;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.behavior-runtime[hidden]{display:none}.behavior-runtime{display:block;color:var(--lightlayer-accent);font-size:11px;margin-top:4px;white-space:normal}.history-raw{font-family:ui-monospace,monospace;font-size:10px!important}.activity-row .grow{min-width:0}.activity-row .grow>b{font-size:13px}.history-detail{line-height:1.5}.zone-card .connection{grid-template-columns:minmax(0,1fr) 12px minmax(0,.9fr) 12px minmax(0,1fr)}
@media(max-width:850px){.live-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.zone-card .connection{grid-template-columns:1fr}.live-metric{padding:12px}.side-live{float:none;display:inline-flex}.live-state-line strong{font-size:17px}}@media(max-width:850px){.sidebar>.zone-button strong{display:flex;gap:6px;align-items:center}.sidebar>.zone-button>span,.sidebar>.side-head,.sidebar>p{display:none}.sidebar>.btn{width:auto!important;flex:0 0 auto;margin:0!important;font-size:12px}.sidebar>.alert,.sidebar>.field{flex:0 0 auto;margin:0!important}.topbar{gap:8px}.brand .small{display:none}.brand b{font-size:16px}.topbar>.tag{font-size:10px;padding:4px 6px}.live-output-list{margin:8px 0}}@media(max-width:480px){.zone-cards{grid-template-columns:1fr}.live-strip{padding:12px}.live-metric b{font-size:22px}.zone-card{padding:13px}.live-metrics{gap:7px}}

/* Align cards within their own grid row, without stretching unrelated rows. */
.zone-cards>.zone-card{display:flex;flex-direction:column;min-width:0;margin:0}
.zone-cards>.zone-card>.zone-top{min-width:0;align-items:flex-start}
.zone-cards>.zone-card>.zone-top>div{min-width:0;overflow-wrap:anywhere}
.zone-cards>.zone-card>.zone-top>.btn{flex-shrink:0}
.zone-cards .live-state-line>.live-pill{white-space:normal;min-width:0;overflow-wrap:anywhere}
.zone-cards .live-activity{align-content:start}
.zone-cards [data-sleep-zone]{flex-wrap:wrap;min-width:0}
.zone-cards [data-sleep-zone]>.grow{min-width:0;overflow-wrap:anywhere}
.zone-cards [data-sleep-zone]>.btn{max-width:100%;white-space:normal}

.scheme-preview{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin-top:12px}.scheme-period{display:flex;flex-direction:column;gap:5px;border:1px solid var(--lightlayer-line);border-radius:8px;padding:10px;min-width:0}.scheme-period span,.scheme-period small{font-size:12px;color:var(--lightlayer-muted)}.scheme-period strong{font-size:21px;color:var(--primary-text-color)}
.scene-card{border:1px solid var(--lightlayer-line);border-radius:12px;padding:12px;margin:10px 0;min-width:0}.scene-card .row{padding:4px 0 10px;gap:12px;flex-wrap:wrap}.scene-card .row .grow{min-width:0;overflow-wrap:anywhere}.scene-card .grid{margin-top:12px}.scene-card .inline{justify-content:flex-end;flex-wrap:wrap}.scene-card .hint{overflow-wrap:anywhere}
.auto-panel{margin-top:12px;padding:12px;border:1px solid var(--lightlayer-line);border-radius:10px;background:var(--primary-background-color,#181c24)}.auto-row{display:flex;flex-direction:column;gap:4px;padding:8px 0;font-size:12px;overflow-wrap:anywhere}.auto-row+.auto-row{border-top:1px solid var(--lightlayer-line)}.auto-row small{color:var(--lightlayer-muted);font-size:11px}.auto-panel[hidden]{display:none}
/* Unified editor surfaces */
.scheme-edit-periods{margin:12px 0}.scheme-edit-period{border:1px solid var(--lightlayer-line);border-radius:10px;padding:12px;display:grid;gap:12px;align-content:start}.scheme-edit-period h3{margin:0}.card>summary,.minor-details>summary{cursor:pointer;font-weight:600;line-height:1.5}.card[open]>summary{margin-bottom:12px}.behavior-card>summary{margin-bottom:0!important}.behavior-card[open]>summary{margin-bottom:12px!important}.zone-check:has(input:disabled){opacity:.6;cursor:default}.zone-check span{min-width:0;overflow-wrap:anywhere}.btn:focus-visible,.zone-button:focus-visible,summary:focus-visible{outline:2px solid var(--primary-color,#58a7f9);outline-offset:3px}.stage .card .card{padding:12px;border:1px solid var(--lightlayer-line);border-radius:10px;margin:12px 0 0}.page-title h1{overflow-wrap:anywhere}.grid>*{min-width:0}.sidebar .side-head{font-size:11px;letter-spacing:.7px}.sidebar .zone-button span{line-height:1.35}.bar .btn{white-space:nowrap}
@media(max-width:600px){.stage,.card{padding:14px}.stage .card{padding:12px 0 0}.bar>.small{flex-basis:100%}.bar>.btn{flex:1}.scheme-edit-periods{grid-template-columns:1fr!important}.page-title{flex-wrap:wrap}}

.picker>.picker-filters{margin:0;padding:0;border:0}.picker-filters>summary{font-size:12px;line-height:1.4}.picker-filters .picker-tools{margin:6px 0}.picker>select{min-height:40px}.picker>.pick-count{font-size:11px}.bar:has(.btn.primary:disabled){position:relative;box-shadow:none}.behavior-card>.grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr))}


.btn.primary,.tab.active,.stage-number,.step-dot{background:var(--secondary-background-color,var(--card-background-color));background:color-mix(in srgb,var(--lightlayer-accent) 16%,var(--card-background-color,#20232b));color:var(--primary-text-color);border:1px solid var(--lightlayer-accent)}
/* Compact overview: controls remain outside frequently refreshed diagnostics. */
.zone-card{padding:14px}.zone-card .zone-top{gap:8px}.zone-card .zone-top h2{margin:2px 0 2px}.zone-card .zone-top .small{line-height:1.35;display:block}.zone-card .zone-top .btn{min-height:36px}
.overview-control{border-top:1px solid var(--lightlayer-line);padding:9px 0 0;margin-top:10px;min-width:0}
.control-power{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;min-width:0}
.control-observed{flex:1 1 74px;min-width:0;display:grid;gap:2px;overflow-wrap:anywhere}.control-state-label{font-size:11px;color:var(--lightlayer-muted)}.control-observed strong{font-size:16px;line-height:1.25;display:flex;align-items:center;gap:6px}.control-observed i{width:8px;height:8px;border-radius:50%;background:var(--lightlayer-muted);flex-shrink:0}.control-observed[data-control-observed=on] i{background:var(--state-light-active-color,#b17c13)}.control-observed[data-control-observed=unknown] i{background:var(--error-color,#dc7777)}
.control-actions{display:flex;flex-wrap:wrap;gap:4px;align-items:center;max-width:100%;min-width:0}.control-power .btn{min-width:44px;min-height:44px;font-size:12px;padding:7px 8px;max-width:100%;overflow-wrap:anywhere}.control-power .btn[aria-pressed=true]{border-color:var(--lightlayer-accent);background:var(--card-background-color);color:var(--primary-text-color);opacity:.85}.control-power .btn[aria-pressed=true]:disabled{cursor:default}.control-more{width:44px;font-size:18px!important;flex-shrink:0}
.control-brightness{margin-top:5px}.control-brightness label{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:8px;align-items:center;font-size:12px;color:var(--primary-text-color)}.control-brightness label>span{grid-column:1;grid-row:1}.control-brightness input{grid-column:2;grid-row:1;width:100%;min-width:0;margin:0;min-height:32px;accent-color:var(--lightlayer-accent)}.control-brightness output{grid-column:3;grid-row:1;font-variant-numeric:tabular-nums;min-width:3ch;text-align:right}.overview-control [hidden]{display:none!important}
.compact-live{margin-top:6px}.compact-live .live-state-line{margin:0 0 4px;justify-content:flex-start}.compact-live .live-detail+.live-detail{margin-top:3px}.compact-live .live-detail .quick-link{margin-left:3px;min-height:28px}.compact-activity{font-size:11px;line-height:1.4;display:flex;align-items:baseline;gap:6px;flex-wrap:wrap;color:var(--lightlayer-muted);margin-top:6px;overflow-wrap:anywhere}.compact-activity .small{font-size:11px;white-space:nowrap}.compact-activity>span:last-child{font-weight:600;color:var(--primary-text-color)}
.live-card-footer{margin-top:auto;padding-top:8px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px 10px}.live-card-footer .live-connections{min-width:0;flex:1 1 130px;border-top:0;margin:0;padding:0}.live-card-footer .live-connections>summary{min-height:32px;line-height:1.4;padding:8px 0;overflow-wrap:anywhere}.live-card-footer .live-connections[open]{flex-basis:100%}.live-card-footer>.quick-link{min-height:32px;flex:0 0 auto;max-width:100%;overflow-wrap:anywhere}.live-card-footer{border-top:1px solid var(--lightlayer-line)}.compact-live:not(:empty){padding-bottom:8px}.live-connection-count{margin-top:10px}.live-card-footer [data-live-detail-zone] .live-activity{min-height:0;margin-top:8px;padding-top:8px}.live-card-footer [data-live-detail-zone] .live-output-list{margin:6px 0}.zone-card [data-sleep-zone]{font-size:12px}.zone-card [data-sleep-zone] .btn{font-size:12px}
@media(max-width:480px){.zone-card{padding:12px}.control-actions{gap:4px}.control-observed strong{font-size:15px}.live-card-footer>.quick-link{min-height:36px}}

/* Keep maintenance tools grouped without hiding the everyday light controls. */
.settings-nav{margin-top:20px}.settings-nav>summary{display:flex;align-items:center;justify-content:space-between;gap:8px;cursor:pointer;list-style:none;border-color:var(--lightlayer-line);font-weight:600}.settings-nav>summary::-webkit-details-marker{display:none}.settings-nav>summary::after{content:'›';font-size:18px;color:var(--lightlayer-muted);line-height:1}.settings-nav[open]>summary::after{transform:rotate(90deg)}.settings-nav>summary:focus-visible{outline:2px solid var(--lightlayer-accent);outline-offset:2px}.settings-nav .settings-links{padding-left:6px;border-left:1px solid var(--lightlayer-line);margin-left:8px}.settings-nav .side-head{font-size:11px;letter-spacing:.7px;margin:12px 8px 6px}


/* Configuration import preview — modal, with a scrollable review and fixed footer. */
.input-group[data-device-row],.target-item[data-device-row]{background:transparent;border:0;border-bottom:1px solid var(--lightlayer-line);border-radius:0;margin:0;padding:12px 0}
[data-device-row] :is(.input-group-header,.target-main){flex-wrap:wrap;overflow-wrap:anywhere}
[data-device-row] .grow{min-width:min(165px,100%);flex:1}
[data-device-row] .target-main>.inline{margin-left:auto;flex-wrap:wrap}
.device-editor h2{overflow-wrap:anywhere}
.device-editor .input-group-settings{display:grid;grid-template-columns:minmax(0,1fr);gap:10px;justify-items:start}
.device-editor .input-group-settings :is(label,details){width:100%;overflow-wrap:anywhere}
.device-editor .input-group-settings select{display:block;width:100%;margin-top:5px;padding:10px;border:1px solid var(--lightlayer-line);border-radius:8px;color:inherit;background:var(--primary-background-color,#171717)}
.device-editor .tuning{grid-template-columns:repeat(auto-fit,minmax(min(100%,190px),1fr))}
.import-dialog{width:min(720px,calc(100vw - 28px));max-width:100%;max-height:min(86vh,760px);margin:auto;padding:0;border:1px solid var(--lightlayer-line);border-radius:16px;background:var(--card-background-color,#20232b);color:var(--primary-text-color,#e4e6ed);box-shadow:0 18px 70px #0006;overflow:hidden}
.import-dialog::backdrop{background:#0008}.import-dialog[open]{display:flex;flex-direction:column}.import-dialog h2{font-size:20px;margin:0 0 5px}.import-dialog h3{font-size:14px;margin:0 0 8px}.import-header{padding:20px 22px 15px;border-bottom:1px solid var(--lightlayer-line)}.import-header .hint{margin:0;overflow-wrap:anywhere}.import-body{padding:16px 22px;overflow:auto;min-height:0;overscroll-behavior:contain}.import-footer{padding:14px 22px;border-top:1px solid var(--lightlayer-line);display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.import-footer .inline{margin-left:auto}.import-list{border:1px solid var(--lightlayer-line);border-radius:10px;overflow:hidden}.import-row{padding:10px 12px;display:flex;align-items:center;gap:10px;border-bottom:1px solid var(--lightlayer-line);min-width:0}.import-row:last-child{border-bottom:0}.import-row label,.import-select-all{display:flex;align-items:center;gap:10px;min-width:0;cursor:pointer}.import-row label{flex:1}.import-row strong,.import-row .small{display:block;overflow-wrap:anywhere}.import-row input,.import-select-all input,.import-option input{width:18px;height:18px;flex:0 0 18px;margin:0;accent-color:var(--lightlayer-accent)}.import-select-all{font-size:13px;font-weight:600;margin:0 0 10px}.import-mode{flex-shrink:0;font-size:12px;font-weight:600;padding:4px 8px;border-radius:20px;border:1px solid var(--lightlayer-line);white-space:nowrap}.import-mode.create{color:var(--success-color,#65a985)}.import-mode.merge{color:var(--lightlayer-accent)}.import-mode.unchanged{color:var(--lightlayer-muted)}.import-warning{color:var(--warning-color,#d97706);font-size:17px;line-height:1;cursor:help;flex:none}.import-options{margin-top:20px}.import-option{border-bottom:1px solid var(--lightlayer-line);padding:11px 0}.import-option:last-child{border-bottom:0}.import-option label{display:flex;align-items:center;gap:10px;cursor:pointer;font-size:14px;font-weight:600}.import-option .small{display:block;margin:5px 0 0 28px;line-height:1.45;overflow-wrap:anywhere}.import-item{display:flex;align-items:center;gap:9px;margin:5px 0 0 28px;font-size:12px;overflow-wrap:anywhere}.import-item[hidden]{display:none}.import-dialog [data-import-error][hidden]{display:none}.import-dialog .hint{font-size:12px}.import-dialog input:focus-visible,.import-dialog button:focus-visible,.import-warning:focus-visible{outline:2px solid var(--lightlayer-accent);outline-offset:3px}.import-option input:disabled+span{opacity:.55}
@media(max-width:480px){.import-dialog{max-height:calc(100dvh - 24px);width:calc(100vw - 20px);border-radius:12px}.import-header,.import-body,.import-footer{padding:14px}.import-row{padding:10px;gap:8px}.import-mode{font-size:11px;padding:4px 6px}.import-footer .inline{width:100%;justify-content:flex-end}.import-dialog h2{font-size:18px}}

/* Lights: fixed navigation, area groups, contextual selection actions. */
[data-bulk-toolbar][hidden], [data-light-row][hidden], .lights-group[hidden], [data-lights-empty][hidden], .list-control .control-brightness[hidden]{display:none!important}
.lights-tools{display:grid;grid-template-columns:minmax(160px,1fr) minmax(112px,180px) minmax(112px,180px);gap:10px;margin-bottom:12px}
.lights-toolbar{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 12px;border:1px solid var(--lightlayer-line);border-radius:10px;background:var(--card-background-color,#20232b);margin:0 0 14px;box-shadow:0 3px 12px #0001}.lights-toolbar .btn{min-height:36px;padding:7px 12px}.lights-toolbar .divider-v{height:26px;width:1px;background:var(--lightlayer-line);margin:0 2px}.lights-select-count{font-weight:600;white-space:nowrap;margin-right:4px}.lights-toolbar .clear-selection{margin-left:auto}
.lights-list-top{display:flex;align-items:center;justify-content:space-between;margin:9px 0 6px;gap:12px;flex-wrap:wrap}.lights-list-top label,.area-check{display:inline-flex;align-items:center;gap:8px;font-size:13px}.lights-list-top input,.area-check input,.lights-row>input{accent-color:var(--lightlayer-accent);width:18px;height:18px;margin:0;cursor:pointer}
.lights-group{margin:0 0 16px}.lights-group>summary{display:flex;align-items:center;gap:10px;padding:12px 3px;cursor:pointer;list-style:none;font-size:15px}.lights-group>summary::-webkit-details-marker{display:none}.lights-group>summary:before{content:'›';font-size:22px;line-height:1;transform:rotate(0deg);transition:transform .15s}.lights-group[open]>summary:before{transform:rotate(90deg)}.lights-group .area-check{margin-left:auto}.lights-rows{border:1px solid var(--lightlayer-line);border-radius:11px;background:var(--card-background-color,#20232b)}
.lights-row{display:grid;grid-template-columns:20px minmax(135px,1.15fr) minmax(145px,1fr) minmax(140px,auto) 36px;gap:12px;align-items:center;padding:11px 14px;border-bottom:1px solid var(--lightlayer-line);min-height:77px;position:relative}.lights-row:last-child{border-bottom:0}.lights-row:has(>input:checked){background:color-mix(in srgb,var(--lightlayer-accent) 7%,transparent)}.lights-name{min-width:0}.lights-name button{background:none;border:0;padding:0;text-align:left;color:inherit;font-weight:650;font-size:15px;overflow-wrap:anywhere}.lights-name .meta,.lights-status .meta{font-size:12px;line-height:1.45;overflow-wrap:anywhere}.lights-status{min-width:0}.lights-status .live-pill{width:max-content;max-width:100%;font-size:11px;padding:3px 7px}.lights-status .management-paused{color:var(--lightlayer-muted);font-weight:600}.lights-status .light-state-text{font-weight:600}.lights-status .meta{margin-top:4px}.lights-status [data-live-action]{font-size:12px;min-height:25px;padding:2px 0}
.list-control{display:flex;align-items:center;justify-content:flex-end;gap:13px;flex-wrap:wrap;min-width:0}.list-control .control-brightness{display:flex;gap:6px;align-items:center;margin:0;width:80px;justify-content:flex-end}.list-control .control-brightness label{display:flex;gap:7px;align-items:center;flex-direction:row;margin:0;min-width:0}
.bulb-slider,.bulb-static{position:relative;display:grid;place-items:center;width:34px;height:48px;flex:none}
.bulb-static[hidden]{display:none}
.bulb-meter{width:30px;height:38px;pointer-events:none;color:var(--bulb-color)}
.bulb-fill{transform-box:fill-box;clip-path:inset(calc(100% - var(--level,0%)) 0 0)}
.bulb-slider:focus-within{outline:2px solid var(--lightlayer-accent);outline-offset:1px;border-radius:8px}
.list-control .control-brightness input{position:absolute;inset:0;grid-area:auto;writing-mode:vertical-lr;direction:rtl;width:100%;height:100%;margin:0;padding:0;cursor:ns-resize;touch-action:none;opacity:0}
.list-control .control-brightness input:disabled{cursor:default}
.list-control .control-brightness output{font-size:12px;min-width:33px;text-align:right;font-variant-numeric:tabular-nums;color:var(--primary-text-color,#e4e6ed)}
.light-power-switch{border:0;border-radius:18px;background:var(--disabled-text-color,#69737e);width:49px;height:28px;padding:3px;position:relative;flex-shrink:0;cursor:pointer}.light-power-switch:before{content:'';display:block;width:22px;height:22px;background:#fff;border-radius:50%;box-shadow:0 1px 3px #0003;transition:transform .15s}.light-power-switch[data-state=on]{background:var(--switch-checked-button-color,var(--lightlayer-accent))}.light-power-switch[data-state=on]:before{transform:translateX(21px)}.light-power-switch:focus-visible,.lights-name button:focus-visible,.light-more:focus-visible{outline:2px solid var(--lightlayer-accent);outline-offset:3px}.light-menu{position:relative;justify-self:end;align-self:center}.light-menu summary{list-style:none;cursor:pointer;width:35px;height:36px;display:grid;place-items:center;font-size:23px;border-radius:6px}.light-menu summary::-webkit-details-marker{display:none}.light-menu[open]{z-index:4}.light-menu[open] summary,.light-menu summary:hover{background:var(--secondary-background-color,#30343b)}.light-menu-items{position:absolute;right:0;top:36px;z-index:4;display:grid;min-width:180px;padding:5px;border:1px solid var(--lightlayer-line);background:var(--card-background-color,#20232b);border-radius:9px;box-shadow:0 6px 16px #0003}.light-menu-items button{display:block;text-align:left;padding:9px;border:0;border-radius:5px;background:none;color:inherit;white-space:nowrap}.light-menu-items button:hover{background:var(--secondary-background-color,#30343b)}.light-menu-items .danger{color:var(--error-color,#e47777)}
.overview-brief{display:flex;align-items:center;gap:12px;justify-content:space-between;padding:11px 0;border-bottom:1px solid var(--lightlayer-line)}.overview-brief:last-child{border-bottom:0}.overview-brief button{background:none;border:0;color:var(--lightlayer-accent);font-weight:600;text-align:left;padding:4px 0}.overview-brief .meta{font-size:12px}
@media(max-width:1050px){.lights-row{gap:9px;grid-template-columns:18px minmax(100px,1fr) minmax(115px,.9fr) minmax(116px,auto) 30px;padding:10px}.list-control{gap:8px}.list-control .control-brightness{width:63px}.bulb-slider,.bulb-static{width:26px}.bulb-meter{width:26px}.light-power-switch{width:43px;height:26px}.light-power-switch:before{width:20px;height:20px}.light-power-switch[data-state=on]:before{transform:translateX(17px)}}
@media(max-width:650px){.lights-tools{grid-template-columns:1fr 1fr;gap:6px}.lights-tools input{grid-column:1/-1}.lights-row{grid-template-columns:18px minmax(0,1fr) minmax(90px,auto) 29px;grid-template-rows:auto auto;gap:5px 8px;padding:10px 8px}.lights-row>input{grid-column:1;grid-row:1/3}.lights-name{grid-column:2;grid-row:1}.lights-status{grid-column:2;grid-row:2}.list-control{grid-column:3;grid-row:1/3;gap:6px;flex-wrap:nowrap}.list-control .control-brightness{flex-direction:column;width:33px}.list-control .control-brightness label{flex-direction:column;gap:2px}.list-control .control-brightness output{text-align:center}.bulb-slider,.bulb-static{height:42px}.light-menu{grid-column:4;grid-row:1/3}.lights-toolbar{gap:5px;padding:7px;top:0}.lights-toolbar .btn{padding:6px 8px;font-size:12px}.lights-toolbar .divider-v{display:none}.lights-toolbar .clear-selection{margin-left:0}.lights-name button{font-size:14px}.lights-status .meta,.lights-name .meta{font-size:11px}.light-menu-items{min-width:155px}}

.control-communication{position:relative;flex:0 0 18px;width:18px;height:18px;min-width:18px;margin:0;padding:0;align-self:center}
.control-communication>summary{list-style:none;display:grid;place-items:center;width:18px;height:18px;padding:0;border-radius:50%;cursor:pointer;color:var(--lightlayer-accent)}
.control-communication>summary::-webkit-details-marker{display:none}
.control-communication[data-control-communication=idle]>summary{color:var(--disabled-text-color,#858b93)}
.control-communication>summary:focus-visible{outline:2px solid var(--lightlayer-accent);outline-offset:2px}
.communication-dot{display:block;width:9px;height:9px;border-radius:50%;background:currentColor}
.control-communication[data-control-communication=pending] .communication-dot{animation:lightlayer-communication 1.15s ease-in-out infinite}
@keyframes lightlayer-communication{0%,100%{opacity:1}50%{opacity:.3}}
.device-result{padding:12px 0;border-bottom:1px solid var(--lightlayer-line)}
.device-result .grow,.device-result .quick-link,.import-dialog .import-body{min-width:0;overflow-wrap:anywhere;white-space:normal}
.device-result .quick-link{text-align:start;font-weight:600;max-width:100%}
.device-result .tag{margin-top:5px;max-width:100%;white-space:normal}
.ms{min-width:0;display:grid;gap:6px;grid-template-columns:minmax(0,1fr)}
.ms>label{color:var(--primary-text-color);font-size:14px;font-weight:600}
.ms-values{display:flex;gap:5px;flex-wrap:wrap;max-height:106px;overflow:auto;overscroll-behavior:contain;min-width:0}
.ms-field{display:flex;flex-wrap:wrap;align-items:center;gap:5px;min-height:44px;padding:5px 9px;border:1px solid var(--lightlayer-line);border-radius:10px;background:var(--primary-background-color);cursor:text}
.ms-field:focus-within{border-color:var(--lightlayer-accent);box-shadow:0 0 0 1px var(--lightlayer-accent)}
.ms .ms-field input[role=combobox]:focus-visible{outline:none!important}
.ms-field:has(.ms-values) input[aria-expanded=false]:placeholder-shown{flex-basis:0;width:0;padding:0;opacity:0}
.ms-field:has(.ms-values) input[aria-expanded=false]:focus{flex-basis:5em;opacity:1}
.ms .ms-field input{flex:1 1 10em;width:4em;min-width:0;height:32px;min-height:0;padding:0 3px;border:0;outline:none;background:transparent;box-shadow:none}
.ms-field>span{color:var(--lightlayer-muted);cursor:pointer;padding:4px}
.ms .ms-chip{display:inline-flex;align-items:center;gap:8px;max-width:100%;min-height:32px;border:0;border-radius:16px;padding:4px 10px;color:var(--primary-text-color);background:color-mix(in srgb,var(--lightlayer-accent) 16%,transparent);font:inherit;font-size:14px;cursor:pointer;white-space:normal;overflow-wrap:anywhere}
.ms .ms-chip span{font-size:18px;color:var(--lightlayer-accent)}
.ms-menu{position:fixed;inset:auto;margin:0;padding:5px;box-sizing:border-box;z-index:1000;flex-direction:column;border:1px solid var(--lightlayer-line);border-radius:12px;background:var(--card-background-color,#202020);color:var(--primary-text-color);box-shadow:0 6px 24px #0003;overflow:auto}
.ms-menu:not([hidden]){display:flex}
.ms-menu [hidden],.ms-menu[hidden]{display:none!important}
.ms-tools{display:flex;align-items:center;gap:12px;padding:0 8px;flex-wrap:wrap}
.ms-tools button{min-height:36px}
.ms-tools button:last-child{margin-left:auto}
.ms-menu [role=listbox]{min-height:0;overflow:auto;overscroll-behavior:contain}
.ms-menu [role=option]{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;min-height:42px;border-radius:8px;cursor:pointer;overflow-wrap:anywhere;box-sizing:border-box}
.ms-menu small{display:block;color:var(--lightlayer-muted);font-size:12px}
.ms-menu [aria-selected=true]{background:color-mix(in srgb,var(--lightlayer-accent) 16%,transparent);font-weight:600}
.ms-menu [aria-selected=true]::after{content:"✓";color:var(--lightlayer-accent)}
.ms-menu [aria-disabled=true]{opacity:.55;cursor:not-allowed}
.ms-menu .ms-focus,.ms-menu [aria-disabled=false]:hover{outline:1px solid var(--lightlayer-accent);outline-offset:-2px}
@media(prefers-reduced-motion:reduce){.control-communication[data-control-communication=pending] .communication-dot{animation:none}}
.control-communication[data-control-communication=error]>summary{color:var(--error-color,#dc7777)}
.control-communication[data-control-communication=error] .communication-dot{width:12px;height:12px;background:none;border:2px solid currentColor;box-sizing:border-box;position:relative}
.control-communication[data-control-communication=error] .communication-dot:after{content:"!";position:absolute;inset:0;display:grid;place-items:center;font-size:9px;line-height:1;font-weight:800}
.control-communication[open]{z-index:5}
.communication-popover{position:absolute;right:0;top:calc(100% + 5px);width:max-content;max-width:min(240px,65vw);padding:8px 10px;border:1px solid var(--lightlayer-line);border-radius:8px;background:var(--card-background-color,#20232b);color:var(--primary-text-color);font-size:12px;line-height:1.4;overflow-wrap:anywhere;box-shadow:0 4px 12px #0003;z-index:5}
.communication-popover .communication-current{font-weight:650;margin-bottom:6px}.communication-popover .communication-heading{font-size:11px;color:var(--lightlayer-muted);margin-bottom:4px}.communication-log{display:grid;grid-template-columns:auto minmax(0,1fr);gap:8px;padding:4px 0;border-top:1px solid var(--lightlayer-line);align-items:baseline}.communication-log time{font-size:11px;color:var(--lightlayer-muted);font-variant-numeric:tabular-nums;white-space:nowrap}.communication-popover .communication-empty{color:var(--lightlayer-muted)}
.communication-announcement{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;pointer-events:none}
.control-switch-stack{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;flex-shrink:0}
.control-switch-stack .control-communication{flex-basis:18px}.control-switch-stack .communication-popover{top:auto;bottom:calc(100% + 5px)}
.compact-live .compact-line,.lights-status .meta{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-height:1.5em}
.compact-live .compact-warning{color:var(--error-color,#dc7777)}
.compact-live .compact-activity{flex-wrap:nowrap;min-height:1.4em}
.compact-live .compact-activity>span:last-child{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}



.catalog-link{display:block;color:var(--primary-color);font:inherit;font-weight:600;font-size:12px;padding:4px 0;border:0;background:transparent;text-align:left;white-space:normal;overflow-wrap:anywhere;cursor:pointer}.catalog-link:hover{text-decoration:underline}.catalog-link:disabled{opacity:.55;cursor:default}
.catalog-grid{display:grid;grid-template-columns:minmax(155px,1.4fr) minmax(100px,.9fr) minmax(130px,1fr) auto;gap:12px;align-items:center;padding:11px 0}.catalog-row,.catalog-heading{border-bottom:1px solid var(--lightlayer-line)}.catalog-heading{font-size:12px;color:var(--lightlayer-muted)}.catalog-grid>div{min-width:0;overflow-wrap:anywhere}.catalog-providers{display:flex;flex-wrap:wrap;gap:5px}.catalog-variant{padding:14px;border:1px solid var(--lightlayer-line);border-radius:8px;margin:10px 0}.catalog-values{display:grid;grid-template-columns:minmax(125px,1fr) minmax(0,2fr);gap:8px 14px;margin:12px 0}.catalog-values dt{color:var(--secondary-text-color);font-size:13px}.catalog-values dd{margin:0;overflow-wrap:anywhere}.catalog-variant .btn{margin-right:5px;margin-top:8px}
@media(max-width:700px){.catalog-heading{display:none}.catalog-grid{grid-template-columns:1fr 1fr}.catalog-row>div:first-child{grid-column:1/-1}.catalog-row>.btn{justify-self:end}.catalog-values{grid-template-columns:minmax(90px,1fr) minmax(0,1.3fr)}}
.catalog-use{border-bottom:1px solid var(--lightlayer-line);padding:10px 0}
.catalog-use>summary{display:flex;align-items:center;gap:12px;flex-wrap:wrap;cursor:pointer;list-style:none}
.catalog-use>summary::before{content:"";width:6px;height:6px;border-right:2px solid currentColor;border-bottom:2px solid currentColor;transform:rotate(-45deg);margin:0 3px}
.catalog-use[open]>summary::before{transform:rotate(45deg)}
.catalog-use[open]{padding-bottom:16px}.catalog-use>.btn{margin-right:6px}
.catalog-use>summary .grow{overflow-wrap:anywhere;min-width:160px}.catalog-use>summary .inventory-status{white-space:nowrap}
@media(max-width:700px){.catalog-use>summary{gap:7px}.catalog-use>summary .grow{flex-basis:75%}}


.catalog-model-detail h4{font-size:15px;margin:0 0 4px;color:var(--primary-text-color)}
.catalog-model-detail .catalog-profile-header{padding:0 0 10px;align-items:flex-start}
.catalog-profile-header>.meta{text-align:right}
.catalog-disclosure>summary{cursor:pointer;font-weight:600;color:var(--primary-text-color);padding:4px 0}
.catalog-disclosure[open]>summary{margin-bottom:10px}
.catalog-disclosure:not(.catalog-variant){border-top:1px solid var(--lightlayer-line);margin-top:12px;padding-top:8px}
.catalog-disclosure section+section,.catalog-evidence+.catalog-evidence{margin-top:16px;padding-top:14px;border-top:1px solid var(--lightlayer-line)}
.catalog-capability-line{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr) minmax(0,1fr);align-items:center;gap:12px;border-bottom:1px solid var(--lightlayer-line);padding:9px 0}
.catalog-capability-line:last-child{border-bottom:0}
.catalog-capability-line>div{min-width:0;overflow-wrap:anywhere}
.catalog-capability-heading{font-size:12px;font-weight:600;color:var(--lightlayer-muted)}
.catalog-capabilities .hint{margin:4px 0 12px}
@media(max-width:700px){.catalog-capability-line{gap:7px;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr) minmax(0,1fr);font-size:12px}.catalog-profile-header>.meta{text-align:left}}

/* Guided new-light setup */
.light-wizard{max-width:1120px;margin:0 auto}
.wizard-progress{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:7px;margin:16px 0}
.wizard-progress-step{display:flex;flex-direction:column;align-items:center;gap:7px;min-width:0;padding:10px 4px;background:transparent;border:1px solid var(--lightlayer-line);border-radius:8px;color:var(--secondary-text-color);font:inherit;text-align:center;overflow-wrap:anywhere;cursor:pointer}
.wizard-progress-step:disabled{opacity:1;cursor:default}.wizard-progress-step.current{border-color:var(--primary-color);color:var(--primary-text-color);background:var(--secondary-background-color)}
.wizard-progress-step span{width:24px;height:24px;border:1px solid var(--lightlayer-line);border-radius:50%;display:grid;place-items:center;font-size:12px}
.wizard-progress-step.current span{background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff)}
.wizard-progress-step.complete span{color:var(--success-color,#4caf50);border-color:var(--success-color,#4caf50)}
.wizard-stage{min-width:0}.wizard-stage>h2{font-size:21px;margin:0 0 8px;outline:none}
.wizard-intro{max-width:82ch;margin:0 0 18px;font-size:14px;line-height:1.55}.wizard-bar{margin-top:16px}
.wizard-switches .gesture-assignment [data-action="assign-input-behavior"],.wizard-switches .gesture-assignment [data-scroll]{display:none}
.wizard-gesture-group{border-top:1px solid var(--lightlayer-line);margin-top:10px;padding-top:10px}
.wizard-summary-row{display:flex;align-items:flex-start;gap:12px;padding:12px 0;border-bottom:1px solid var(--lightlayer-line)}
.wizard-summary-row:last-child{border-bottom:0}.wizard-summary-row .grow{min-width:0}.wizard-summary-value{margin-top:6px;overflow-wrap:anywhere}.wizard-summary-value small{color:var(--secondary-text-color)}
.wizard-summary-row .btn{flex-shrink:0}.wizard-review .scheme-preview{margin-top:8px}
@media(max-width:600px){.wizard-progress{grid-template-columns:repeat(3,minmax(0,1fr))}.wizard-progress-step{padding:7px 3px}.wizard-stage>h2{font-size:19px}.wizard-bar{flex-wrap:wrap}.wizard-bar .btn{min-width:0}.wizard-bar .grow{display:none}.wizard-summary-row{gap:7px}}

/* Shared picker geometry: search, selection/action, filters, count. No positional
   margins dependent on the expanded filter height. Paired output cards share
   header/picker/list rows, including translated or wrapped descriptions. */
.list-add{align-items:center;gap:8px;min-width:0}
.list-add>.btn{margin-bottom:0;min-height:40px}
.list-add>select{min-height:40px;align-self:stretch}
.picker>select[hidden]{display:none!important}
.picker-combo{position:relative;min-width:0}
.picker-combo-row,.state-combo-row{display:flex;align-items:stretch;min-height:40px;border:1px solid var(--lightlayer-line);border-radius:8px;background:var(--primary-background-color,#181c24);overflow:hidden}
.picker-combo-row:focus-within,.state-combo-row:focus-within{outline:2px solid var(--lightlayer-accent);outline-offset:1px}
.picker-combo-row input,.state-combo-row input{min-width:0;width:100%;flex:1;background:transparent!important;border:0!important;outline:none!important;box-shadow:none!important;padding:9px 10px;color:inherit;font:inherit}
.picker-toggle,.state-combo-row [data-state-toggle]{background:transparent!important;border:0!important;border-radius:0!important;color:inherit;min-width:36px;font:inherit;padding:0 10px;cursor:pointer}
.picker-toggle:hover,.state-combo-row [data-state-toggle]:hover{background:var(--secondary-background-color,#333845)!important}
.list-add:has(>.picker){display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-rows:auto auto auto;gap:7px 9px;align-items:center}
.list-add:has(>.btn~.btn){grid-template-columns:minmax(0,1fr) auto auto}
.list-add>.picker{display:contents}
.list-add>.picker>.picker-combo{grid-column:1;grid-row:1;align-self:stretch}
.list-add:has(>.picker)>.btn{grid-row:1;min-width:0;align-self:stretch}
.list-add>.picker>.picker-filters{grid-column:1/-1;grid-row:2}
.list-add>.picker>.pick-count{grid-column:1/-1;grid-row:3}
@media(max-width:600px){
  .list-add:has(>.picker):has(>.btn~.btn){grid-template-columns:repeat(2,minmax(0,1fr))}
  .list-add:has(>.btn~.btn)>.picker>.picker-combo{grid-column:1/-1}
  .list-add:has(>.picker):has(>.btn~.btn)>.btn{grid-row:2;white-space:normal}
  .list-add:has(>.btn~.btn)>.picker>.picker-filters{grid-row:3}
  .list-add:has(>.btn~.btn)>.picker>.pick-count{grid-row:4}
  .list-add:not(:has(>.picker))>select{flex-basis:0}
}
.output-layout{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:10px 18px;margin:17px 0;align-items:start}
.stage .output-layout>.output-card{min-width:0;margin:0;padding:0;border:0;box-shadow:none;background:transparent}
.output-card>.output-heading>h2,.output-card>.output-heading>h3{margin:0 0 7px;line-height:1.35;font-size:16px}
.output-card>.output-heading>.hint{margin:0;line-height:1.5}
.output-card>.list-add{margin:0;align-self:start}
.output-card>.output-items{align-self:start;min-width:0;overflow-wrap:anywhere}
.output-items>.empty,.output-items>.target-item:first-child{margin-top:0}
.output-extra{margin-top:10px}
@supports(grid-template-rows:subgrid){
  /* Size both cards for the longer one. The admin library button and
     relay power hint each need a row. Unknown layouts keep normal flow. */
  .output-layout:has(>.output-card>:nth-child(4)){--output-rows:4}
  .output-layout:has(>.output-card>:nth-child(5)){--output-rows:5}
  .output-layout:not(:has(>.output-card>:nth-child(6)))>.output-card{display:grid;grid-row:span var(--output-rows,3);grid-template-rows:subgrid;align-self:stretch;row-gap:10px}
  .output-card>.output-items{grid-row-end:-1}
  .output-card>.quick-link{justify-self:start;white-space:normal;overflow-wrap:anywhere;text-align:start}
  .grid:has(>.field):not(:has(>:not(.field),>.field.check,>.field>:nth-child(3)))>.field{display:grid;grid-template-rows:subgrid;grid-row:span 2;align-self:stretch;row-gap:7px;align-items:start}
  .grid:has(>.field>.hint):not(:has(>:not(.field),>.field.check,>.field>:nth-child(4),>.field>:nth-child(3):not(.hint)))>.field{display:grid;grid-template-rows:subgrid;grid-row:span 3;align-self:stretch;row-gap:7px;align-items:start}
}
.wiring-shortcut{margin:12px 0}
.wiring-conflict .row .grow{min-width:0;overflow-wrap:anywhere}

/* Equal hierarchy and spacing for default and custom WHEN nodes. */
.connection>.node{display:flex;flex-direction:column;justify-content:flex-start;align-items:stretch}
.connection>.node.trigger>b{font-weight:600;line-height:1.35}
.connection>.node.trigger>small{margin-top:5px;line-height:1.4;overflow-wrap:anywhere}
.connection>.node.trigger>small+small{margin-top:7px}
.field input[readonly]{cursor:default}
.wake-status,.behavior-summary-text .behavior-runtime{white-space:pre-line;overflow-wrap:anywhere;line-height:1.55}
.wake-status{border-top:1px solid var(--lightlayer-line);padding-top:6px}
.wake-preview{font-variant-numeric:tabular-nums}
.wake-preview progress,.wake-preview input{width:100%;margin:8px 0 16px;accent-color:var(--lightlayer-accent)}
.wake-preview input{min-height:32px;margin-bottom:0}
.wake-test{width:min(540px,calc(100vw - 28px))}
.wake-test [hidden]{display:none}
.wake-test-target{padding:10px 0;border-bottom:1px solid var(--lightlayer-line);overflow-wrap:anywhere;line-height:1.55;font-variant-numeric:tabular-nums}
.wake-test-target:first-child{padding-top:0}
.wake-test-target .small{display:block;margin-bottom:4px}
.wake-test [role=status]{line-height:1.5;margin:12px 0 0}
.wake-test [data-wake-plan]:empty+[role=status]{margin:0}
.rename-dialog .import-header h2,.rename-dialog .import-header p{overflow-wrap:anywhere}
.rename-dialog .import-body>.field,.rename-dialog .import-body>.grid{margin:0 0 16px}
.rename-dialog .import-body .row{padding-inline:0}
.rename-dialog .import-body .grow{min-width:0;overflow-wrap:anywhere}
.rename-dialog .import-body .field.check{margin-top:0}
.rename-dialog .import-footer .inline{justify-content:flex-end}

/* Connection map: one flat content hierarchy, regardless of rule type. */
.connection>.node{font-family:inherit;text-align:left;gap:6px;min-width:0}
.connection>.node>.node-label{margin:0 0 2px}
.wire-branch,.wire-load,.wire-fed,.wire-title{display:block;min-width:0;overflow-wrap:anywhere}
.wire-branch+.wire-branch,.wire-branch+.entity-pill,.wire-branch+.graph-item,.entity-pill+.wire-branch{border-top:1px solid var(--lightlayer-line);margin-top:9px;padding-top:9px}
.wire-title{font-size:12px;line-height:1.45;font-weight:600;color:var(--lightlayer-accent);margin-bottom:5px}
.wire-branch{container:branch / inline-size}
.wire-pair{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:32px;align-items:start;--junction:10px;--wire:var(--lightlayer-accent)}
.map-route .wire-pair{--junction:21px}
.wire-fed,.wire-fed .wire-load{position:relative}
.wire-fed:before,.wire-fed .wire-load:before,.wire-fed .wire-load:after{content:"";position:absolute;pointer-events:none}
.wire-fed:before{top:var(--junction);left:-27px;width:10px;border-top:1px solid var(--wire)}
.wire-fed .wire-load{--y:var(--junction)}
.wire-fed .wire-load+.wire-load{--y:calc(var(--junction) + 6px)}
.wire-fed .wire-load:before{top:var(--y);left:-17px;width:12px;border-top:1px solid var(--wire)}
.wire-fed .wire-load:after{top:calc(var(--y) - 3px);left:-11px;width:6px;height:6px;border:solid var(--wire);border-width:1px 1px 0 0;transform:rotate(45deg)}
.wire-fed .wire-load:not(:last-child):before{height:calc(100% + 6px);border-left:1px solid var(--wire)}
.wire-fed .wire-load:not(:first-child):not(:last-child):before{height:100%}
@container branch (max-width:210px){
  .wire-pair{grid-template-columns:minmax(0,1fr);gap:0}
  .wire-fed{margin-left:24px;padding-top:5px}
  .wire-fed:before{left:-17px;top:0;width:0;height:calc(var(--junction) + 5px);border-left:1px solid var(--wire)}
}
.wire-branch .map-node{box-sizing:border-box;margin:0}
.wire-load+.wire-load{padding-top:6px}
.connection .graph-item,.connection .entity-pill{display:block;border:0;background:none;padding:0;margin:0;min-width:0;font:inherit;line-height:1.4;overflow-wrap:anywhere}
.connection .graph-item+.graph-item,.connection .entity-pill+.entity-pill{border-top:1px solid var(--lightlayer-line);padding-top:6px}
.connection .graph-item>b,.connection .entity-pill>b{font-size:13px;font-weight:600;line-height:1.4;margin:0;display:block}
.connection .graph-item>small,.connection .entity-pill>small,.connection>.node>small{font-size:11px;font-weight:400;line-height:1.4;margin:3px 0 0;color:var(--lightlayer-muted)}
.connection .entity-pill>.state-dot{vertical-align:middle;margin-right:5px}
.connection .entity-pill>.graph-entity-name{display:inline;vertical-align:middle}
.graph-entity-name{font-weight:600}
.state-combo{position:relative}
.combo-results{position:absolute;top:calc(100% + 3px);left:0;right:0;z-index:30;max-height:250px;overflow:auto;background:var(--card-background-color,#20232b);border:1px solid var(--lightlayer-line);border-radius:8px;box-shadow:0 6px 16px #0005}
.combo-results.combo-above{top:auto;bottom:calc(100% + 3px)}
.combo-results[hidden],.combo-results button[hidden]{display:none!important}
.combo-results button{display:block;width:100%;text-align:left;padding:9px;background:none;border:0;color:inherit;overflow-wrap:anywhere;font:inherit;cursor:pointer}
.combo-results button:hover,.combo-results button:focus,.combo-results button.combo-active{background:var(--secondary-background-color,#333845)}
.combo-results button[aria-selected="true"]{font-weight:600;color:var(--lightlayer-accent)}
.combo-empty{padding:10px;color:var(--lightlayer-muted);font-size:12px}
/* Replacement mapping review uses the existing modal and responsive grid. */
.mapping-switch-dialog .import-body>h3{margin:18px 0 8px}
.mapping-switch-dialog .grid>.card{margin:0;min-width:0;overflow-wrap:anywhere}
.mapping-switch-dialog .import-body>.meta{margin-bottom:10px}
.mapping-switch-dialog .import-row input:checked+span strong{color:var(--lightlayer-accent)}
.mapping-switch-dialog .import-body>.hint{margin-top:12px}

/* Additional declarative IF guards, shared with the local When editor. */
.rule-conditions{display:flex;flex-direction:column;gap:12px;margin:16px 0 0;min-width:0}
.rule-conditions h4{font-size:14px;margin:0;font-weight:600}
.rule-conditions>.hint{margin:0;line-height:1.5}
.rule-condition-row{border:1px solid var(--lightlayer-line);border-radius:10px;padding:12px;min-width:0}
.rule-condition-head{display:flex;align-items:end;gap:10px;justify-content:space-between;margin-bottom:12px}
.rule-condition-head>.field{flex:1}
.rule-condition-head>.btn{min-height:40px}
.grid.rule-condition-fields{grid-template-columns:minmax(0,2fr) minmax(100px,.7fr) minmax(120px,1fr);align-items:start}
.rule-if-summary{display:flex;flex-direction:column;gap:5px;border-top:1px solid var(--lightlayer-line);padding-top:10px;margin-top:8px;min-width:0}
.rule-if-summary small{display:block;overflow-wrap:anywhere}
.rule-if-summary .rule-if-mode{font-weight:600}
@media(max-width:850px){.grid.rule-condition-fields{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.grid.rule-condition-fields>.field:first-child{grid-column:1/-1}}
@media(max-width:480px){.grid.rule-condition-fields{grid-template-columns:minmax(0,1fr)}.rule-condition-head{flex-wrap:wrap}.rule-condition-head>.field{flex-basis:100%}}

/* Small contextual help, consistent across configuration forms. */
.field-help-label{display:flex;align-items:center;justify-content:flex-start;gap:6px;min-width:0;max-width:100%}
.field-help-label>label{min-width:0;margin:0}
.field-help-wrapped{align-items:flex-start}
.field-help-wrapped>label{flex:1;min-width:0}
button.field-help-button{position:relative;flex:none;display:inline-grid;place-items:center;box-sizing:border-box;width:24px;height:24px;margin-block:-3px;padding:0;border:0;border-radius:50%;background:transparent;color:var(--secondary-text-color,#aeb6c4);font:600 11px/1 system-ui,sans-serif;cursor:help;touch-action:manipulation}
button.field-help-button::before{content:'';position:absolute;inset:4px;border:1px solid var(--divider-color,#59616d);border-radius:50%;pointer-events:none}
button.field-help-button:hover,button.field-help-button[aria-expanded="true"]{color:var(--primary-color,#1595c6)}
button.field-help-button:hover::before,button.field-help-button[aria-expanded="true"]::before{border-color:var(--primary-color,#1595c6)}
button.field-help-button:focus-visible{outline:2px solid var(--primary-color,#1595c6);outline-offset:3px}
.field-help-tip{box-sizing:border-box;position:fixed;inset:auto;margin:0;z-index:10000;width:max-content;max-width:min(360px,calc(100vw - 16px));max-height:min(440px,calc(100vh - 16px));overflow:auto;padding:14px 16px;border:1px solid var(--divider-color,#525c68);border-radius:10px;background:var(--card-background-color,#242831);color:var(--primary-text-color,#eee);box-shadow:0 6px 24px rgba(0,0,0,.32);font:400 13px/1.5 system-ui,sans-serif;text-align:left;white-space:normal;overflow-wrap:anywhere;overscroll-behavior:contain}
.field-help-tip[hidden]{display:none!important}
.field-help-tip>strong{display:block;color:var(--primary-text-color,#eee);font-size:14px;font-weight:700;line-height:1.35;margin:0 0 8px}
.field-help-tip p{margin:0;color:var(--primary-text-color,#eee)}
.field-help-tip p+p{margin-top:7px}
.field-help-tip dl{margin:10px 0 0}
.field-help-tip dt{color:var(--primary-text-color,#eee);font-weight:650;line-height:1.4;margin:0 0 3px;padding-top:9px;border-top:1px solid var(--divider-color,#525c68)}
.field-help-tip dt:first-child{padding-top:8px}
.field-help-tip dd{margin:0 0 9px;color:var(--primary-text-color,#eee);line-height:1.5}
.field-help-tip dd:last-child{margin-bottom:0}

/* Keep the settings disclosure in the same scroll strip as the main destinations. */
@media(max-width:850px){
  .sidebar{display:flex;align-items:center;width:100%;gap:6px;overflow-x:auto;overflow-y:hidden;padding:7px 12px;white-space:nowrap;scrollbar-width:thin;scroll-padding-inline:12px}
  .sidebar .settings-nav{display:contents}
  .sidebar .settings-nav[open]::details-content{display:contents}
  .sidebar .settings-nav:not([open]) .settings-links{display:none}
  .sidebar .settings-nav[open] .settings-links{display:flex;align-items:center;gap:6px;padding:0 0 0 8px;margin:0}
  .sidebar .settings-links .side-head,.sidebar .settings-links .zone-button span{display:none}
  .sidebar .zone-button{display:flex;align-items:center;width:auto;flex:none;margin:0!important;min-height:44px;padding:9px 10px;border-radius:8px;font-size:13px}
  .sidebar .zone-button strong{font-size:13px;margin:0}
}
.lights-tools :is(input,select){
  min-width:0;width:100%;margin:0;font:inherit;font-size:14px;color:var(--primary-text-color,#e4e6ed);
  background:var(--card-background-color,#20232b);border:1px solid var(--lightlayer-line);
  border-radius:9px;padding:8px 10px;min-height:40px
}
.lights-tools input::placeholder{color:var(--lightlayer-muted);opacity:1}
.lights-list-top .inline{gap:0}
.lights-list-top [data-lights-layout]:first-child{border-radius:9px 0 0 9px}
.lights-list-top [data-lights-layout]:last-child{border-radius:0 9px 9px 0;margin-left:-1px}
.lights-list-top [aria-pressed=true]{
  position:relative;border-color:var(--lightlayer-accent);font-weight:650;
  background:color-mix(in srgb,var(--lightlayer-accent) 16%,var(--card-background-color,#20232b))
}
.lights-list-top label,.area-check{min-height:32px}
.lights-row>input{width:24px;height:24px;justify-self:center}
.lights-name button,.quick-link{min-height:24px}
.area-check{min-width:32px;justify-content:center}
.lights-group>summary{padding-block:6px}
.lights-group>summary strong{min-width:0;overflow-wrap:anywhere}
.lights-group>summary .small,.area-check{flex-shrink:0}
.quick-link,.eyebrow,.live-pill.active,.live-metric[data-live-filter=active] b{color:color-mix(in srgb,var(--lightlayer-accent) 48%,var(--primary-text-color,#e4e6ed))}
.quick-link{text-decoration:underline;text-underline-offset:3px}
.live-pill.problem,.btn.danger,.live-metric[data-live-filter=problem] b{color:color-mix(in srgb,var(--error-color,#f06e6e) 56%,var(--primary-text-color,#e4e6ed))}

.editor :is(button,input,select,summary,textarea):focus-visible{outline:2px solid var(--lightlayer-accent);outline-offset:2px}
[data-room-scenes] .scene-row{flex-wrap:wrap;gap:12px;padding:14px 0}
.scene-row .grow{min-width:min(100%,160px);overflow-wrap:anywhere}
.scene-row .inline{gap:6px}
[data-room-scenes] .scene-row+h2{margin-top:24px}
@media(max-width:650px){
  .lights-tools :is(input,select),.lights-list-top .btn,.scene-row .btn{min-height:44px}
  .lights-tools input{font-size:16px}
  .scene-row .inline{width:100%}
  .scene-row .inline>.btn{flex:1;padding-inline:8px}
  .lights-list-top{gap:8px;margin-block:12px}
  .lights-name button{min-height:32px}
}
@media(prefers-reduced-motion:reduce){
  .shell *,.shell *::before,.shell *::after{transition-duration:0s!important;animation-duration:0s!important;animation-iteration-count:1!important;scroll-behavior:auto!important}
}
`;
