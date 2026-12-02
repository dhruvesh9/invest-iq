"""Create/upgrade the configured database and seed demo data before deployment."""
import os
from dotenv import load_dotenv
from app import db


def main():
    load_dotenv(db.ROOT/'.env', override=False)
    # Preview builds must not migrate a database inherited from Production.
    # Deliberate preview migrations require both an opt-in and separate URLs.
    if os.getenv('VERCEL') and os.getenv('VERCEL_ENV')!='production':
        if os.getenv('ALLOW_PREVIEW_MIGRATIONS','false').lower()!='true':
            print('Skipping database changes outside Vercel Production.')
            return
        preview=os.getenv('PREVIEW_DATABASE_URL','')
        preview_direct=os.getenv('PREVIEW_DATABASE_URL_UNPOOLED','')
        from urllib.parse import urlsplit
        def identity(url):
            parts=urlsplit(url)
            return ((parts.hostname or '').replace('-pooler',''),parts.path)
        primary={identity(os.getenv('DATABASE_URL','')),identity(os.getenv('DATABASE_URL_UNPOOLED',''))}
        if not db.is_postgres(preview) or not db.is_postgres(preview_direct) or not identity(preview)[0] or identity(preview)!=identity(preview_direct) or identity(preview) in primary:
            raise ValueError('Preview migrations require separate PREVIEW_DATABASE_URL and PREVIEW_DATABASE_URL_UNPOOLED')
        db.init_db(preview,preview_direct)
        print('Isolated preview database migrations and demo seeding complete.')
        return
    target=db.database_target()
    direct=os.getenv('DATABASE_URL_UNPOOLED') if db.is_postgres(target) else None
    db.init_db(target,direct)
    print('Invest IQ database migrations and demo seeding complete.')


if __name__=='__main__':
    main()
