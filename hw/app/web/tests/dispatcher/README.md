# B05 · ชุดทดสอบ web/lib/dispatcher.ts (อยู่นอกโปรเจกต์)
```bash
cd /workspace/.agent-team/20261219-045101-aeko/work/B05
docker run -d --name voc-b05-pgtest -e POSTGRES_DB=voc -e POSTGRES_USER=voc -e POSTGRES_PASSWORD=voc-test -p 127.0.0.1:55432:5432 postgres:16-alpine
sleep 6; docker exec -i voc-b05-pgtest psql -q -U voc -d voc < /workspace/plans/voiceofcustomer/app/web/db/schema.sql
cp /workspace/plans/voiceofcustomer/app/web/lib/rules.ts run/
sed 's#from "./rules";#from "./rules.ts";#' /workspace/plans/voiceofcustomer/app/web/lib/dispatcher.ts > run/dispatcher.ts
(cd run && DATABASE_URL=postgresql://voc:voc-test@127.0.0.1:55432/voc node dispatcher.test.mjs)   # 17/17
cp /workspace/plans/voiceofcustomer/app/web/lib/{dispatcher,rules}.ts src/ && npx tsc -p tsconfig.json   # strict type-check
docker rm -f voc-b05-pgtest
```
