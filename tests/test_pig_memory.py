import unittest
from unittest.mock import patch
from pathlib import Path
from uuid import uuid4

from src.pig_memory import GroupMemory

OWNER = '10001'


class MemoryTests(unittest.TestCase):
    def test_permissions_isolation_and_persistence(self):
        path = Path('.review-tests') / (str(uuid4()) + '.sqlite3')
        memory = GroupMemory(str(path), owner=OWNER)
        self.assertIsNone(memory.remember(1, OWNER, '你好'))
        self.assertIn('只有', memory.remember(1, '42', '记住：测试资料'))
        self.assertIn('只有', GroupMemory(str(path), owner='').remember(1, '', '记住：未配置'))
        self.assertEqual(memory.read(1), [])
        self.assertIn('记住啦', memory.remember(1, OWNER, '记住：测试资料'))
        self.assertEqual(GroupMemory(str(path), owner=OWNER).read(1), ['测试资料'])
        self.assertEqual(memory.read(2), [])
        self.assertIn('已经', memory.remember(1, OWNER, '记住：测试资料'))
        self.assertEqual(len(memory.read(1)), 1)
        self.assertIn('要记住什么', memory.remember(1, OWNER, '记住：'))
        self.assertIn('太长', memory.remember(1, OWNER, '记住：' + '字' * 2001))

    def test_history_window_no_expiry_and_group_isolation(self):
        path = Path('.review-tests') / (str(uuid4()) + '.sqlite3')
        memory = GroupMemory(str(path), owner=OWNER)
        with patch('src.pig_memory.time.time', return_value=1795967940):
            for i in range(42):
                memory.add_turn(1, str(i), f'question{i}', f'answer{i}')
            history = GroupMemory(str(path), owner=OWNER).history(1)
            self.assertEqual(len(history), 80)
            self.assertIn('question2', history[0]['content'])
            self.assertEqual(memory.history(2), [])
            memory.remember(1, OWNER, '记住：长期')
        with patch('src.pig_memory.time.time', return_value=1895968000):
            self.assertEqual(len(memory.history(1)), 80)
            self.assertEqual(memory.read(1), ['长期'])
            memory.add_turn(1, '42', '新的问题', '新的回答')
            self.assertEqual(len(memory.history(1)), 80)

    def test_owner_reset_only_clears_current_group_context(self):
        memory = GroupMemory(str(Path('.review-tests') / (str(uuid4()) + '.sqlite3')), owner=OWNER)
        memory.add_turn(1, '42', '问题', '回答')
        memory.add_turn(2, '42', '其他群', '回答')
        memory.remember(1, OWNER, '记住：长期资料')
        self.assertIsNone(memory.reset_context(1, OWNER, '如何重置'))
        self.assertIn('只有', memory.reset_context(1, '42', '重置'))
        self.assertEqual(len(memory.history(1)), 2)
        for command in ['重置', '重置上下文']:
            self.assertIn('已重置', memory.reset_context(1, OWNER, command))
            self.assertEqual(memory.history(1), [])
        self.assertEqual(len(memory.history(2)), 2)
        self.assertEqual(memory.read(1), ['长期资料'])

    def test_list_and_delete_one_memory_in_current_group(self):
        memory = GroupMemory(str(Path('.review-tests') / (str(uuid4()) + '.sqlite3')), owner=OWNER)
        memory.remember(1, OWNER, '记住：甲')
        memory.remember(2, OWNER, '记住：乙')
        memory.add_turn(1, '42', '问题', '回答')
        self.assertIn('编号 1：甲', memory.manage(1, OWNER, '查看记忆'))
        self.assertIn('只有', memory.manage(1, '42', '删除记忆 1'))
        self.assertIn('只有', memory.manage(1, '42', '查看记忆'))
        self.assertIn('未删除', memory.manage(1, OWNER, '删除记忆 2'))
        for command in ['删除记忆', '删除记忆 全部', '删除记忆 1 2']:
            self.assertIn('用法', memory.manage(1, OWNER, command))
        self.assertEqual(memory.read(1), ['甲'])
        self.assertIn('已删除', memory.manage(1, OWNER, '删除记忆 1'))
        self.assertEqual(memory.read(1), [])
        self.assertEqual(memory.read(2), ['乙'])
        self.assertEqual(len(memory.history(1)), 2)
        self.assertIn('未删除', memory.manage(1, OWNER, '删除记忆 1'))
        self.assertIn('还没有', memory.manage(1, OWNER, '查看记忆'))
        for i in range(6):
            memory.remember(1, OWNER, f'记住：条目{i}')
        self.assertIn('第 2/2 页', memory.manage(1, OWNER, '查看记忆 2'))
        self.assertIn('页码请输入', memory.manage(1, OWNER, '查看记忆 0'))
