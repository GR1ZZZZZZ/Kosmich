import subprocess
import time

# Пути к скриптам
main_bot_script = "C:\\python\\MilkGram\\Bot.py"

while True:
    try:
        main_process = subprocess.Popen(["python", main_bot_script])
        main_process.wait()
    except Exception as e:
        print(f"Произошла ошибка: {e}")

    print("Боты завершили работу. Перезапуск через 1 секунду...")
    time.sleep(1)
