-- Applies to this migration role in this database only. Application and migration
-- URLs currently use the same role. Role defaults apply to new server sessions;
-- verify SHOW values through the pooled endpoint after deployment.
DO $policy$
BEGIN
    EXECUTE format('ALTER ROLE %I IN DATABASE %I SET statement_timeout = %L', current_user, current_database(), '10s');
    EXECUTE format('ALTER ROLE %I IN DATABASE %I SET idle_in_transaction_session_timeout = %L', current_user, current_database(), '10s');
    EXECUTE format('ALTER ROLE %I IN DATABASE %I SET lock_timeout = %L', current_user, current_database(), '3s');
END
$policy$;
