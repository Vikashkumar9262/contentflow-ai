export const BASE = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
export async function request(path, token, {method='GET', body, raw=false}={}) {
  const headers = token ? {Authorization:`Bearer ${token}`} : {};
  if(body && !(body instanceof FormData)) {headers['Content-Type']='application/json';body=JSON.stringify(body);}
  const response=await fetch(`${BASE}${path}`,{method,headers,body});
  if(!response.ok){let detail;try{detail=(await response.json()).detail;}catch{};throw new Error(typeof detail==='string'?detail:`Request failed (${response.status})`);}
  return raw ? response.blob() : response.json();
}
export function download(blob,name){const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
