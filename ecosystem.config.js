module.exports = { 

  apps: [{ 

    name: 'rag-chatbot-8989', 

    script: 'myenv/bin/uvicorn', 

    args: 'genaiapp.main:app --host 0.0.0.0 --port 8989', 

    cwd: '/home/parthi/rag-chatbot-8989', 

    interpreter: 'none', 

    env: { 

      PYTHONPATH: '/home/parthi/rag-chatbot-8989', 

    }, 

    instances: 1, 

    autorestart: true, 

    watch: false, 

    max_memory_restart: '2G', 

    error_file: './logs/err.log', 

    out_file: './logs/out.log', 

    log_file: './logs/combined.log', 

    time: true 

  }] 

} 