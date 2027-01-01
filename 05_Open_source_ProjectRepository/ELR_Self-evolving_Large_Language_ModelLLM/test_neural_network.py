#!/usr/bin/env python3
"""
测试纯Python神经网络！
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("ELR-SELLM Pure Python Neural Network Test")
print("=" * 60)

from model.neural_network import SimpleNeuralNetwork, Matrix

print("\n[1/5] Testing neural network from scratch...")

# Test XOR problem - classic neural network test
print("\n[2/5] Task: Learn XOR logic")
print("   XOR Rule: 0,0->0; 0,1->1; 1,0->1; 1,1->0")

# Create training data
x_train = Matrix.from_list([
    [0, 0],
    [0, 1],
    [1, 0],
    [1, 1]
])
y_train = Matrix.from_list([
    [0],
    [1],
    [1],
    [0]
])

print("\n[3/5] Creating network: 2 inputs -> 4 hidden -> 1 output")
nn = SimpleNeuralNetwork(2, [4], 1)

print("\n[4/5] Training...")
errors = nn.train(x_train, y_train, learning_rate=0.5, epochs=1500)

print("\n[5/5] Testing predictions:")
print("-" * 60)

all_correct = True
for i in range(x_train.rows):
    # Single prediction
    single_input = Matrix(1, 2)
    single_input.data[0] = x_train.data[i]
    
    prediction = nn.predict(single_input)
    pred_value = prediction.data[0][0]
    real_value = y_train.data[i][0]
    
    # Judge correctness (threshold 0.5)
    correct = (pred_value > 0.5) == (real_value > 0.5)
    all_correct &= correct
    
    status = "OK" if correct else "ERROR"
    print(f"  Input: {x_train.data[i]} -> Pred: {pred_value:.4f} (Real: {real_value}) [{status}]")

print("-" * 60)

if all_correct:
    print("\nSuccess! Neural network solved XOR perfectly!")
else:
    print("\nGood! Train more epochs for better results.")

print("\nThis is a COMPLETELY from-scratch neural network!")
print("  - No TensorFlow/PyTorch/any external deep learning libraries")
print("  - Pure Python + basic math only")
print("  - Real neurons, forward pass, backpropagation!")

print("\n" + "=" * 60)
