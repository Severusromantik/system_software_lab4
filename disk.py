import os

class Disk:
    def __init__(self, filename, n_blocks=1024, block_size=512):
        self.filename = filename
        self.n_blocks = n_blocks
        self.block_size = block_size
        if not os.path.exists(filename):
            with open(filename, "wb") as f:
                f.write(b"\x00" * (n_blocks * block_size))

    def read_block(self, block_id):
        with open(self.filename, "rb") as f:
            f.seek(block_id * self.block_size)
            return f.read(self.block_size)

    def write_block(self, block_id, data):
        data = data.ljust(self.block_size, b"\x00")[:self.block_size]
        with open(self.filename, "rb+") as f:
            f.seek(block_id * self.block_size)
            f.write(data)