# Multipass Assembler 
A two-pass assembler for the E20 instruction set architecture, written in Python. This assembler converts E20 assembly language programs into binary machine code.

## Overview
The E20 is a 16-bit RISC-style instruction set architecture with:
- 8 general-purpose registers ($0 through $7)
- 16-bit instructions
- Support for arithmetic, logic, memory, and control flow operations
- Two-pass assembly process for forward label resolution

## Features
### Full Standard Instruction Sets 
- Arithmetic operations (add, sub, addi)
- Logic operations (and, or)
- Comparison (slt, slti)
- Memory operations (lw, sw)
- Control flow (j, jal, jr, jeq)
- Special instructions (nop, halt)
- Pseudo-instructions (movi)
- Assembler directive (.fill)

### Labels
- Forward and backward label references
- Multiple labels per line
- Labels in front or back position

### Error Handling 
- Undefined label detection
- Duplicate label detection
- Invalid instruction format detection
- Missing operand detection
- Invalid register detection

### Formatting and Syntax Flexability 
- Case-insensitive instructions
- Flexible whitespace
- Inline and full-line comments

## Installation 
### Prerequisites: 
- Python 3.8 or higher
- bitstring library
- argparse library
- regex library
- logging library for extra debug messages

### Setup 
```
pip install bitstring
pip install argparse 
pip install regex 
pip install logging 
```

## Usage 
### Basic Usage 
```
python3 assembler.py <input_file.txt> [--output_file <output_file_name.bin>] 
```
### Arguments 
- input_file (required): path to assembly file
- --output_file (optional; use --output_file or --o flag): file name to write to
  - If unspecified, will write to out.bin or out (n).bin if name in use
  - Specified name will overwrite file if it exists
  - Default output.bin will always create a new file
 
## Instruction Set 
### Supported Instrutions 
| Instruction | Format | Syntax | Description |
|-------------|--------|--------|-------------|
| `add` | R-type | `add $d, $a, $b` | `$d = $a + $b` |
| `sub` | R-type | `sub $d, $a, $b` | `$d = $a - $b` |
| `or` | R-type | `or $d, $a, $b` | `$d = $a \| $b` |
| `and` | R-type | `and $d, $a, $b` | `$d = $a & $b` |
| `slt` | R-type | `slt $d, $a, $b` | `$d = ($a < $b) ? 1 : 0` |
| `jr` | R-type | `jr $a` | Jump to address in `$a` |
| `addi` | I-type | `addi $d, $s, imm` | `$d = $s + imm` |
| `slti` | I-type | `slti $d, $s, imm` | `$d = ($s < imm) ? 1 : 0` |
| `lw` | I-type | `lw $d, offset($s)` | `$d = Memory[$s + offset]` |
| `sw` | I-type | `sw $s, offset($d)` | `Memory[$d + offset] = $s` |
| `jeq` | I-type | `jeq $a, $b, offset` | If `$a == $b`, PC += offset |
| `j` | J-type | `j address` | Jump to address |
| `jal` | J-type | `jal address` | Jump and link to address |
| `movi` | Pseudo | `movi $d, imm` | `$d = imm` (expands to `addi $d, $0, imm`) |
| `nop` | Special | `nop` | No operation |
| `halt` | Special | `halt` | Halt execution (jump to self) |
| '.fill' | Special | '.fill imm' | Fill address with signed number or label address value | 


### Instruction Format: 
1. One instruction per line
2. **Case-insensitive**: `ADD`, `add`, and `Add` are equivalent
3. **Whitespace**: Flexible spacing around operands and commas
4. **Comments**: 
   - `#` starts a comment (rest of line is ignored)
   - Both inline and full-line comments supported
  
### Label Format: 
- Must start with a letter
- Can contain letters, numbers, and underscores
- End with a colon `:`
- Can appear before or after an instruction on the same line
- Multiple labels can mark the same instruction

### Immediate Values
Immediates can be:
- **Integers**: `5`, `-10`, `100`
- **Labels**: `start`, `loop`, `end`
  - Automatically resolved to line numbers
  - Support forward references (label used before definition)


**Size Limits:**
- 7-bit signed immediates: -64 to 63 (for I-type)
- 13-bit unsigned addresses: 0 to 8191 (for J-type)

### Memory References

Memory operations use the format: `offset($register)`

```assembly
lw $1, 0($2)      # Load from address in $2
lw $3, 10($4)     # Load from address $4 + 10
sw $5, -5($6)     # Store to address $6 - 5
lw $7, label($0)  # Load from address label + $0
```

### Example Program
```assembly
# Fibonacci sequence calculator
# Computes first N Fibonacci numbers

        addi $1, $0, 1      # F(0) = 1
        addi $2, $0, 1      # F(1) = 1
        addi $3, $0, 10     # Counter N = 10
        
loop:   add $4, $1, $2      # F(n) = F(n-1) + F(n-2)
        add $1, $0, $2      # Shift: F(n-1) = F(n-2)
        add $2, $0, $4      # Shift: F(n-2) = F(n)
        addi $3, $3, -1     # Decrement counter
        jeq $3, $0, end     # If counter == 0, exit
        j loop              # Continue loop
        
end:    halt                # Stop execution
```
## File Formats 
### Input File
- Can accept any plaintext assembly file 
-   Includes .asm, .s, .txt

### Output File (.bin)
- Output always written in binary
- Default file format (.bin)
- Big-endian byte order
- 2 bytes (16 bits) per instruction
- Can be loaded directly into simulator

## Technical Details

### Two-Pass Assembly Process

**Pass 1: Symbol Table Construction**
1. Read through entire source file
2. Track line numbers (non-comment, non-empty lines)
3. Build label dictionary: `{label_name: line_number}`
4. Queue forward label references for later resolution

**Pass 2: Code Generation & Resolution**
1. Generate machine code for each instruction
2. Resolve backward label references (already in symbol table)
3. Queue forward references with partial instruction
4. After first pass, resolve all forward references
5. Update queued instructions with correct addresses
6. Write complete binary output




