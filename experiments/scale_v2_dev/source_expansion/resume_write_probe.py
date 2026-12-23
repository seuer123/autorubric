"""Resume the immutable v1 dispatcher audit with per-object transport recovery."""
import concurrent.futures
import json
import time
import urllib.error
import http.client
from pathlib import Path
import bank_write_probe as probe


class SavingPool(concurrent.futures.ThreadPoolExecutor):
    def map(self, fn, records):
        def durable(record):
            target=probe.DEST/'receipts'/(record['record_id']+'.json')
            if target.is_file():
                row=json.loads(target.read_bytes())
                if row['source_sha256']!=record['native_sha256']:raise ValueError('Frozen source mismatch')
                return row
            for attempt in range(1,4):
                try:
                    row=fn(record)
                    probe.keep(target,row)
                    return row
                except (urllib.error.URLError,TimeoutError,http.client.HTTPException,ConnectionError,OSError) as exc:
                    probe.keep(probe.DEST/'transport'/(record['record_id']+'-'+str(attempt)+'.json'),
                        {'id':record['record_id'],'attempt':attempt,'error_class':type(exc).__name__})
                    if attempt==3:raise
                    time.sleep(attempt)
        return super().map(durable,records)


if __name__=='__main__':
    for sub in ('receipts','transport'):(probe.DEST/sub).mkdir(exist_ok=True)
    probe.keep(probe.DEST/'recovery.json',{'original_script_sha256':probe.sha(Path(probe.__file__).read_bytes()),
        'adapter_sha256':probe.sha(Path(__file__).read_bytes()),'first_run':'Transient TLS error, no completed output. Partial original transfer not metered.',
        'scope':'The same immutable protocol, source-byte hashes and per-object function are rerun. Only transport exceptions receive up to two retries and each sanitized result is cached immediately.'})
    probe.ThreadPoolExecutor=SavingPool
    probe.main()
