"""Bind the producer's call-ID-to-native-response contract without executing it."""
from inventory import *
def main():
 path='src/benchmark_api_mcp.py';b=read_web(BASE+path);a=b.decode().splitlines()
 nums=[450,453,454,556,557,665,666,667,669,671,672,1030,1036,1037,1050]
 lines={str(i):a[i-1] for i in nums}
 assert 'msg.tool_call_id == tool_call_id' in lines['453'] and 'return msg.content' in lines['454']
 assert 'tool_call_dict.get("id")' in lines['557'] and '"tool_output_raw": tool_output' in lines['672']
 save('call_binding.json',{'url':BASE+path,'sha256':sha(b),'lines':lines})
if __name__=='__main__':main()
