import subprocess

def get_logs():
    try:
        res = subprocess.run(["docker-compose", "logs", "--tail", "50", "backend"], 
                             cwd=r"c:\Users\shrey\OneDrive\Desktop\AI Data Analyst", 
                             capture_output=True, text=True)
        with open(r"c:\Users\shrey\OneDrive\Desktop\AI Data Analyst\backend_logs.txt", "w") as f:
            f.write(res.stdout)
            f.write("\n--- STDERR ---\n")
            f.write(res.stderr)
    except Exception as e:
        with open(r"c:\Users\shrey\OneDrive\Desktop\AI Data Analyst\backend_logs.txt", "w") as f:
            f.write(str(e))

if __name__ == "__main__":
    get_logs()
