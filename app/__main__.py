"""Start Invest IQ locally. Settings are loaded from mvp/.env by app.main."""
import uvicorn
if __name__=='__main__':
    uvicorn.run('app.main:app',host='127.0.0.1',port=8000,reload=True)
