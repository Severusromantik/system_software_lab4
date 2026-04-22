import struct

class OpenFile:
    def __init__(self, inode_id):
        self.inode_id = inode_id
        self.offset = 0

class Kernel:
    def __init__(self, driver):
        self.dr = driver
        self.opened_files = {}
        self.open_counts = {}
        self.root_inode_id = 0

    def _get_free_fd(self):
        fd = 0
        while fd in self.opened_files:
            fd += 1
        return fd

    def open(self, name):
        inode_id = self._lookup(name)
        if inode_id is None:
            return -1

        fd = self._get_free_fd()
        self.opened_files[fd] = OpenFile(inode_id)
        self.open_counts[inode_id] = self.open_counts.get(inode_id, 0) + 1
        return fd

    def close(self, fd):
        if fd in self.opened_files:
            file_obj = self.opened_files.pop(fd)
            inode_id = file_obj.inode_id
            self.open_counts[inode_id] -= 1
            self._cleanup_if_unlinked(inode_id)

    def seek(self, fd, offset):
        if fd in self.opened_files:
            inode = self.dr.read_inode(self.opened_files[fd].inode_id)
            if offset < 0: return
            self.opened_files[fd].offset = offset

    def read(self, fd, size):
        if fd not in self.opened_files: return b""

        f_obj = self.opened_files[fd]
        inode = self.dr.read_inode(f_obj.inode_id)

        bytes_to_read = min(size, inode.size - f_obj.offset)
        if bytes_to_read <= 0: return b""

        result = bytearray()
        while len(result) < bytes_to_read:
            l_block = f_obj.offset // self.dr.disk.block_size
            p_block = self.dr.get_physical_block(inode, l_block)

            block_offset = f_obj.offset % self.dr.disk.block_size
            remaining_in_block = self.dr.disk.block_size - block_offset
            can_read = min(bytes_to_read - len(result), remaining_in_block)

            if p_block == 0:
                result.extend(b"\x00" * can_read)
            else:
                data = self.dr.disk.read_block(p_block)
                result.extend(data[block_offset: block_offset + can_read])

            f_obj.offset += can_read
        return bytes(result)

    def write(self, fd, data):
        if fd not in self.opened_files: return 0

        f_obj = self.opened_files[fd]
        inode = self.dr.read_inode(f_obj.inode_id)

        bytes_written = 0
        while bytes_written < len(data):
            l_block = f_obj.offset // self.dr.disk.block_size
            p_block = self.dr.get_physical_block(inode, l_block)

            if p_block == 0:
                p_block = self.dr.allocate_block()
                if l_block < 4:
                    inode.direct[l_block] = p_block
                self.dr.write_inode(f_obj.inode_id, inode)

            block_offset = f_obj.offset % self.dr.disk.block_size
            can_write = min(len(data) - bytes_written, self.dr.disk.block_size - block_offset)

            block_data = bytearray(self.dr.disk.read_block(p_block))
            block_data[block_offset: block_offset + can_write] = data[bytes_written: bytes_written + can_write]
            self.dr.disk.write_block(p_block, block_data)

            bytes_written += can_write
            f_obj.offset += can_write

        if f_obj.offset > inode.size:
            inode.size = f_obj.offset
            self.dr.write_inode(f_obj.inode_id, inode)
        return bytes_written

    def create(self, name):
        new_id = None
        for i in range(1, 50):
            if self.dr.read_inode(i).type == 0:
                new_id = i
                break

        if new_id is not None:
            from fs_driver import Inode
            self.dr.write_inode(new_id, Inode(type_id=1, links=1))
            self._add_to_directory(name, new_id)
            return True
        return False

    def link(self, source, dest):
        inode_id = self._lookup(source)
        if inode_id is not None:
            inode = self.dr.read_inode(inode_id)
            inode.links += 1
            self.dr.write_inode(inode_id, inode)
            self._add_to_directory(dest, inode_id)
            return True
        return False

    def unlink(self, name):
        inode_id = self._lookup(name)
        if inode_id is not None:
            self._remove_from_directory(name)
            inode = self.dr.read_inode(inode_id)
            inode.links -= 1
            self.dr.write_inode(inode_id, inode)
            self._cleanup_if_unlinked(inode_id)

    def truncate(self, name, new_size):
        inode_id = self._lookup(name)
        if inode_id is None:
            return

        inode = self.dr.read_inode(inode_id)
        old_size = inode.size

        old_block_count = (old_size + 511) // 512
        new_block_count = (new_size + 511) // 512

        if new_size < old_size:
            for i in range(4):
                if i >= new_block_count and inode.direct[i] != 0:
                    self.dr.free_block(inode.direct[i])
                    inode.direct[i] = 0

            if new_block_count <= 4 and inode.indirect != 0:
                indirect_data = struct.unpack("128I", self.dr.disk.read_block(inode.indirect))
                for b_num in indirect_data:
                    if b_num != 0:
                        self.dr.free_block(b_num)

                self.dr.free_block(inode.indirect)
                inode.indirect = 0

        inode.size = new_size
        self.dr.write_inode(inode_id, inode)

    def _lookup(self, name):
        root = self.dr.read_inode(self.root_inode_id)
        if root.direct[0] == 0: return None
        data = self.dr.disk.read_block(root.direct[0])
        for i in range(0, self.dr.disk.block_size, 32):
            entry = data[i:i + 32]
            entry_name = entry[:28].decode('utf-8').strip('\x00')
            if entry_name == name:
                return struct.unpack("I", entry[28:32])[0]
        return None

    def _add_to_directory(self, name, inode_id):
        root = self.dr.read_inode(self.root_inode_id)
        if root.direct[0] == 0:
            root.direct[0] = self.dr.allocate_block()
            self.dr.write_inode(self.root_inode_id, root)

        data = bytearray(self.dr.disk.read_block(root.direct[0]))
        for i in range(0, self.dr.disk.block_size, 32):
            if data[i] == 0:
                data[i:i + 28] = name.encode('utf-8')[:28].ljust(28, b'\x00')
                data[i + 28:i + 32] = struct.pack("I", inode_id)
                break
        self.dr.disk.write_block(root.direct[0], data)

    def _remove_from_directory(self, name):
        root = self.dr.read_inode(self.root_inode_id)
        if root.direct[0] == 0: return
        data = bytearray(self.dr.disk.read_block(root.direct[0]))
        for i in range(0, self.dr.disk.block_size, 32):
            entry_name = data[i:i + 28].decode('utf-8').strip('\x00')
            if entry_name == name:
                data[i:i + 32] = b"\x00" * 32
                break
        self.dr.disk.write_block(root.direct[0], data)

    def _cleanup_if_unlinked(self, inode_id):
        inode = self.dr.read_inode(inode_id)
        open_count = self.open_counts.get(inode_id, 0)
        if inode.links <= 0 and open_count <= 0:
            for b in inode.direct:
                if b != 0: self.dr.free_block(b)
            from fs_driver import Inode
            self.dr.write_inode(inode_id, Inode())