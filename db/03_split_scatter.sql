USE bank;
-- Tables this small fit in ONE range (=one leaseholder = one busy node). Pre-split and scatter
-- so reads/writes are spread over all nodes during the load test. Harmless to re-run.
ALTER TABLE accounts       SPLIT AT SELECT gen_random_uuid() FROM generate_series(1, 11);
ALTER TABLE transfers      SPLIT AT SELECT gen_random_uuid() FROM generate_series(1, 11);
ALTER TABLE ledger_entries SPLIT AT SELECT gen_random_uuid() FROM generate_series(1, 11);
ALTER TABLE accounts       SCATTER;
ALTER TABLE transfers      SCATTER;
ALTER TABLE ledger_entries SCATTER;
