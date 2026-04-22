import struct

INODE_FORMAT = "III 4I I"
INODE_SIZE = struct.calcsize(INODE_FORMAT)

class Inode:
    def __init__(self, type_id=0, links=0, size=0, direct=None, indirect=0):
        self.type = type_id
        self.links = links
        self.size = size
        self.direct = list(direct) if direct else [0, 0, 0, 0]
        self.indirect = indirect

    def pack(self):
        return struct.pack(INODE_FORMAT, self.type, self.links, self.size, *self.direct, self.indirect)

    @classmethod
    def unpack(cls, data):
        u = struct.unpack(INODE_FORMAT, data)
        return cls(u[0], u[1], u[2], u[3:7], u[7])

class FSDriver:
    def __init__(self, disk):
        self.disk = disk

    def mkfs(self, n_inodes):
        bitmap = bytearray(self.disk.block_size)
        n_inode_blocks = (n_inodes * INODE_SIZE) // self.disk.block_size + 1
        for i in range(1 + n_inode_blocks): self._set_bit(bitmap, i, 1)
        self.disk.write_block(0, bitmap)
        for i in range(n_inodes): self.write_inode(i, Inode())

    def _set_bit(self, bitmap, i, val):
        if val: bitmap[i // 8] |= (1 << (i % 8))
        else: bitmap[i // 8] &= ~(1 << (i % 8))

    def allocate_block(self):
        bitmap = bytearray(self.disk.read_block(0))
        for i in range(len(bitmap) * 8):
            if not (bitmap[i // 8] & (1 << (i % 8))):
                self._set_bit(bitmap, i, 1)
                self.disk.write_block(0, bitmap)
                return i
        return 0

    def free_block(self, block_id):
        if block_id == 0: return
        bitmap = bytearray(self.disk.read_block(0))
        self._set_bit(bitmap, block_id, 0)
        self.disk.write_block(0, bitmap)

    def write_inode(self, id, inode):
        offset = 512 + (id * INODE_SIZE)
        block, b_off = divmod(offset, 512)
        data = bytearray(self.disk.read_block(block))
        data[b_off:b_off+INODE_SIZE] = inode.pack()
        self.disk.write_block(block, data)

    def read_inode(self, id):
        offset = 512 + (id * INODE_SIZE)
        block, b_off = divmod(offset, 512)
        return Inode.unpack(self.disk.read_block(block)[b_off:b_off+INODE_SIZE])

    def get_physical_block(self, inode, logical_idx):
        if logical_idx < 4: return inode.direct[logical_idx]
        if inode.indirect == 0: return 0
        indirect_data = self.disk.read_block(inode.indirect)
        pointers = struct.unpack(f"{512//4}I", indirect_data)
        return pointers[logical_idx - 4]