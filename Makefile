up:        ## build and start everything (3 nodes + haproxy + init + app)
	docker compose up -d --build
	docker compose logs -f init
down:      ## stop, keep data
	docker compose down
reset:     ## stop and WIPE all data
	docker compose down -v
logs:
	docker compose logs -f app
test:
	pytest tests/ -v
load:
	python loadtest/concurrent_transfers.py --total 5000 --workers 50
load-hot:
	python loadtest/concurrent_transfers.py --total 3000 --workers 50 --hot 5 --dup-rate 0.05
stats:
	./scripts/node_stats.sh
kill-node:
	./scripts/kill_node.sh roach2
start-node:
	./scripts/start_node.sh roach2
