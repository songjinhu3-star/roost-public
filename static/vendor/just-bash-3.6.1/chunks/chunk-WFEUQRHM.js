import{createRequire} from"node:module";const require=createRequire(import.meta.url);
function n(e){return e instanceof Error?e.message:String(e)}function t(e){return typeof e=="object"&&e!==null&&"code"in e&&typeof e.code=="string"?e.code:e instanceof Error?/^(E[A-Z]+)\b/.exec(e.message)?.[1]:void 0}export{n as a,t as b};
