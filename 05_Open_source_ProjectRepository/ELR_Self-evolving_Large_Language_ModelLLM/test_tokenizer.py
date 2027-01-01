"""测试中文Tokenizer"""

from model.model import SimpleCharTokenizer

# 创建Tokenizer
t = SimpleCharTokenizer()

print(f"词汇表大小: {t.vocab_size}")
print(f"支持的字符数量: {len(t.chars)}")
print()

# 测试中文编码
test_texts = [
    "碳硅协同",
    "ELR-SELLM",
    "和清寂静",
    "人工智能",
    "你好世界"
]

for text in test_texts:
    encoded = t.encode(text)
    decoded = t.decode(encoded)
    has_unk = any(idx == t.char_to_idx['<UNK>'] for idx in encoded)
    status = "OK" if not has_unk else "包含UNK"
    print(f"文本: {text}")
    print(f"  编码: {encoded}")
    print(f"  解码: {decoded}")
    print(f"  状态: {status}")
    print()
