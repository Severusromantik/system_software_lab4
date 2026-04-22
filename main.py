from disk import Disk
from fs_driver import FSDriver, Inode
from kernel import Kernel


def main():
    disk = Disk("vdisk.bin", 1024, 512)
    driver = FSDriver(disk)
    kernel = Kernel(driver)

    print(
        "FS Lab4 Shell. Команди: mkfs, ls, create, open, close, read, write, seek, link, unlink, truncate, stat, exit")

    while True:
        line = input("$ ").split()
        if not line: continue
        cmd = line[0]
        args = line[1:]

        try:
            if cmd == "mkfs":
                driver.mkfs(int(args[0]))
                driver.write_inode(0, Inode(type_id=2, links=1))
                print(f"Систему ініціалізовано на {args[0]} інодів.")

            elif cmd == "ls":
                root = driver.read_inode(0)
                if root.direct[0]:
                    data = disk.read_block(root.direct[0])
                    for i in range(0, 512, 32):
                        if data[i] != 0:
                            name = data[i:i + 28].decode('utf-8').strip('\x00')
                            id = int.from_bytes(data[i + 28:i + 32], 'little')
                            print(f"{id}\t{name}")

            elif cmd == "create":
                kernel.create(args[0])
                print(f"Файл '{args[0]}' створено.")

            elif cmd == "open":
                fd = kernel.open(args[0])
                print(f"Файл відкрито, fd={fd}")

            elif cmd == "close":
                kernel.close(int(args[0]))
                print(f"fd {args[0]} закрито.")

            elif cmd == "read":
                data = kernel.read(int(args[0]), int(args[1]))
                print(f"Прочитано: {data.decode('utf-8', 'ignore')}")

            elif cmd == "write":
                text = " ".join(args[1:]).encode()
                kernel.write(int(args[0]), text)
                print("Записано успішно.")

            elif cmd == "seek":
                kernel.seek(int(args[0]), int(args[1]))
                print(f"Зміщення встановлено на {args[1]}")

            elif cmd == "link":
                kernel.link(args[0], args[1])
                print(f"Створено посилання {args[1]} -> {args[0]}")

            elif cmd == "unlink":
                kernel.unlink(args[0])
                print(f"Посилання '{args[0]}' видалено.")

            elif cmd == "truncate":
                kernel.truncate(args[0], int(args[1]))
                print(f"Розмір '{args[0]}' змінено на {args[1]}")

            elif cmd == "stat":
                id = kernel._lookup(args[0])
                if id is not None:
                    node = driver.read_inode(id)
                    type_str = "DIR" if node.type == 2 else "FILE"
                    print(f"Inode: {id} | Type: {type_str} | Links: {node.links} | Size: {node.size} bytes")
                    print(f"Blocks: Direct: {node.direct} | Indirect: {node.indirect}")
                else:
                    print(f"Помилка: Файл '{args[0]}' не знайдено.")

            elif cmd == "exit":
                break
            else:
                print("Невідома команда.")
        except Exception as e:
            print(f"Помилка виконання: {e}")


if __name__ == "__main__":
    main()