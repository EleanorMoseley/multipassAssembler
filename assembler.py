from venv import logging
from bitstring import Bits, BitArray
import argparse
import re
import logging 

# Logger Setup for Debugging and Information Output 
# DEBUG - detailed debugging output 
# INFO - general information and error messages
# CRITICAL – none, only default print statements 

logging.basicConfig(format='%(levelname)s:%(message)s', level=logging.CRITICAL)

#Argparse setup 
parser = argparse.ArgumentParser()
parser.add_argument('input_file', type=str, help='Input assembly file')
parser.add_argument('--output_file', type=str, help='Output machine code file name', required=False, default='out.bin')
args = parser.parse_args()

#Const Definitions 
#  Groups [label:] [opticode ] [$reg, ] [$reg, ] [$reg] [immediate] [immediate($reg)] [label:] [other]
FRONTLABELS = 1
OP = 2 
REG1 = 3
REG2 = 4
REG3 = 5
MEM = 6
IMMGROUP = 7
BACKLABELS = 8
OTHER = 9

# Next To Do: 
# - Handle label references after first pass

# Assembly Instruction Types 
THREEREG = 0 # opticode, $reg, $reg, $reg           *
TWOREGIMM = 1   # opticode, $reg, $reg, immediate   * 
ONEREG = 2    # opticode, $reg                      *
REGIMMREG = 3 # opticode, $reg, imm($reg)           *
IMM = 4     # opticode, immediate                   *
REGIMM = 5  # opticode, $reg, immediate             * 
NOP = 6    # no operation                           *           
HALT = 7   # halt instruction                       *
FILL = 8   # jump instruction                       *

#Bit Structure Types
FOURIMM = 0  # 3 opcode bits, 3 x 3 reg bits, 4 imm bits
SEVENIMM =  1 # 3 opcode bits, 2 x 3 reg bits, 7 imm bits
TENSET = 2   # 3 opcode bits, 3 reg bits, 6 unused bits, 4 imm bits 
THIRTEENIMM = 3 # 3 opcode bits, 13 imm bits 

# (label: [label: label:]) (opticode) ($reg,) ($reg,) ($reg ) (immediate) (immediate($reg)) (label: label: ) (other)
SPLITREGEX = r'(^(?:\w+\s*\:\s*)+)?(\.?\w+\b)\s*(\$\d+\b\s*)?(?:(?:\,)(\s*\$\d+\b\s*))?(?:(?:\,)(\s*\$\d+\b\s*))?(?:\,)?\s*(-?\w+\s*\(\s*\$\d\s*\))?\s*(-?\w+(?!\s*\:)\b)?\s*(.+\:\s*)?\s*(.*)'
# Opcode Reference Dictionary
# Format: [assembly parse type, output bit structure type, opcode bits, funct bits (if applicable)]
OPCODE  = {
    'add' : [THREEREG, FOURIMM, Bits(bin='000'), Bits(bin='0000')],
    'sub' : [THREEREG, FOURIMM, Bits(bin='000'), Bits(bin='0001')],
    'or'  : [THREEREG, FOURIMM, Bits(bin='000'), Bits(bin='0010')],
    'and' : [THREEREG, FOURIMM, Bits(bin='000'), Bits(bin='0011')], 
    'slt' : [THREEREG, FOURIMM, Bits(bin='000'), Bits(bin='0100')],
    'jr'  : [ONEREG, TENSET, Bits(bin='000'), Bits(bin='0000001000')],
    'slti': [TWOREGIMM, SEVENIMM, Bits(bin='111'), 7],
    'lw'  : [REGIMMREG, SEVENIMM, Bits(bin='100'), 7],
    'sw'  : [REGIMMREG, SEVENIMM, Bits(bin='101'), 7],
    'jeq' : [TWOREGIMM, SEVENIMM, Bits(bin='110'), 7],
    'addi': [TWOREGIMM, SEVENIMM, Bits(bin='001'), 7],
    'j'   : [IMM, THIRTEENIMM, Bits(bin='010'), 13],
    'jal' : [IMM, THIRTEENIMM, Bits(bin='011'), 13], 
    'movi': [REGIMM, SEVENIMM, Bits(bin='001'), 7],      # pseudo-instruction: addi $reg, $0, immediate
    'nop' : [NOP, NOP, Bits(int = 0, length = 16), None],          # no operation
    'halt': [HALT, THIRTEENIMM, Bits(bin='010'), None],     # Same as jump to self
    '.fill': [FILL, NOP, None, None]     # pseudo-instruction: .fill current location with imm value 
}   

# Label Dictionary 
# Format: {label string : line number (int)}
# Created during first pass of assembly file read 
labelDict = {}

# Queue of label references before definition
# Format: [(unknown label (string), line number (int), instruction line (splitLine))]
labelReferencedQueue = []  

completedInstructions = []  # List of completed instruction bit arrays, in order of line number, for output to file

# Open file 
file = open(args.input_file, 'r') # If open fails, auto throws OSError 

# Read file line by line
lineNumber = 0 
inpLineNum = 0 
while (line := file.readline()): # For each line in file 
    inpLineNum += 1 # Increase line read num count
    line = line.split('#', 1)[0]  # Remove any inline comments 
    line = line.strip().lower() #Remove leading/ trailing whitespace and make all lowercase 
    if not line:   # Skip empty lines and comments
        continue 
    # PRINT INSTRUCTIONS 
    logging.info(f"{lineNumber}({inpLineNum}): {line}")
    try: 
        splitLine = re.search(SPLITREGEX, line, flags=re.IGNORECASE)      # Split instructions into components
        logging.debug(splitLine.groups())  # Debug: print split line components
    except AttributeError:
        raise ValueError(f"Error: Invalid instruction format on line {inpLineNum}:\n'{line}'")
    if not splitLine: # If no match, invalid instruction format
        raise ValueError(f"Error: Invalid instruction format on line {inpLineNum}:\n'{line}'") 

    # DEBUG 
    if logging.getLogger().isEnabledFor(logging.DEBUG):
        logging.debug("Dictionary: " + str(labelDict)) 
        logging.debug("Queue: {\n")
        for element in labelReferencedQueue:
            logging.debug(element)
        logging.debug("\n}")

    # LABELS 
    # Front labels 
    if (frontLabel := splitLine.group(FRONTLABELS)):   # If front label exists, add to label dictionary
        logging.debug("Front Label: " + str(frontLabel))
        frontLabel = re.split(r'(\w+\s*\:)', frontLabel) # Seperate each into group, and and in-between chars are also grouped
        logging.debug("Front Label: " + str(frontLabel))
        if frontLabel: 
            try: 
                for labelMatch in frontLabel:
                    label = labelMatch.replace(" ", "") #Remove spaces
                    if not label: # Empty spaces, skip
                        continue
                    elif ':' not in label:  # Check for valid label format
                        raise ValueError(f"Error: Invalid label format '{label}' on line {inpLineNum}:\n {line}")
                    elif not label[0].isalpha():    # Check for label starting with digit
                        raise ValueError(f"Error: Invalid label format '{label}' on line {inpLineNum}: \n {line}")
                    elif label in labelDict:    # Check for duplicate label definition
                        raise ValueError(f"Error: Duplicate label definition '{label}' on line {inpLineNum}: \n {line}")
                    else: 
                        label = label.replace(":", "").strip() # Remove colon and trailing whitespace 
                        labelDict[label] = lineNumber    # Add label to dictionary with current line number
            except TypeError:
                pass

    # Back 
    if (backLabel := splitLine.group(BACKLABELS)):   # If back label exists
        if (splitLine.group(OTHER).replace(" ", "")):   # Check for invalid extra characters after back label
            raise ValueError(f"Error: Invalid characters '{splitLine.group(OTHER)}' after back label on line {inpLineNum}:\n {line}")
        backLabel = re.split(r'(\w+\s*\:)', backLabel) # Seperate labels 
        try: 
            for labelMatch in backLabel:
                label = labelMatch.replace(" ", "") #Remove spaces
                if not label: # Empty spaces, skip
                    continue
                elif ':' not in label:  # Check for valid label format
                    raise ValueError(f"Error: Invalid label format '{label}' on line {inpLineNum}: \n {line}")
                elif not label[0].isalpha():   # Check for label starting with digit or non-alphabetic character
                    raise ValueError(f"Error: Invalid label format '{label}' on line {inpLineNum}: \n {line}")
                elif label in labelDict:    # Check for duplicate label definition
                    raise ValueError(f"Error: Duplicate label definition '{label}' on line {inpLineNum}: \n {line}")
                else:
                    label = label.replace(":", "").strip() # Remove colon and trailing whitespace 
                    labelDict[label] = lineNumber+1    # Add label to dictionary with current line number
        except TypeError: 
            pass 
    structure = OPCODE.get(splitLine.group(OP).strip().lower(), None)  # Get instruction structure from opcode dictionary
    if structure is None:   #Quit on invalid opcode
        raise ValueError(f"Error: Invalid opcode '{splitLine.group(OP)}' on line {inpLineNum}: \n {line}")
    
    logging.debug("Print Label Dictionary After Processing Labels for Current Line:")
    logging.debug(labelDict)  # Debug: print label dictionary after processing labels for current line

    outputBits = BitArray(structure[2])  # Start output bits with opcode bits

    logging.info("All groups: %s", splitLine.groups())

     # three register instruction 
    if structure[0] == THREEREG:   
        logging.debug("THREEREG")
        try: 
            regD = int(re.search(r'\$(\d)', splitLine.group(REG1)).group(1))   # Get register numbers from split line
            regA = int(re.search(r'\$(\d)', splitLine.group(REG2)).group(1))
            regB = int(re.search(r'\$(\d)', splitLine.group(REG3)).group(1))
        except TypeError: 
            if splitLine.group(REG1) is None or splitLine.group(REG2) is None or splitLine.group(REG3) is None:
                raise ValueError(f"Error: Missing register operand on line {inpLineNum}:\n {line}")
            else:
                raise ValueError(f"Error: Invalid register operand on line {inpLineNum}:\n {line}")
        outputBits.append(BitArray(uint=regA, length=3))
        outputBits.append(BitArray(uint=regB, length=3))
        outputBits.append(BitArray(uint=regD, length=3))
        outputBits.append(structure[3])  # Append funct bits
    # two register + immediate instruction
    elif structure[0] == TWOREGIMM:
        logging.debug("TWOREGIMM")
        try: 
            regDst = int(re.search(r'\$(\d)', splitLine.group(REG1)).group(1))   # Get register numbers from split line
            regSrc = int(re.search(r'\$(\d)', splitLine.group(REG2)).group(1))
        except TypeError:
            if splitLine.group(REG1) is None or splitLine.group(REG2) is None:
                raise ValueError(f"Error: Missing register operand on line {inpLineNum}:\n {line}")
            else:
                raise ValueError(f"Error: Invalid register operand on line {inpLineNum}:\n {line}")
        outputBits.append(BitArray(uint=regDst, length=3))
        outputBits.append(BitArray(uint=regSrc, length=3))
        try: 
            immValue = splitLine.group(IMMGROUP).strip()
        except TypeError:
            raise ValueError(f"Error: Missing immediate operand on line {inpLineNum}:\n {line}")
        
        logging.debug("TWOREGIMM Print Value: " + str(immValue))

        if (immValue == re.search(r'\$', immValue)):    # If immediate is register raise error 
            raise ValueError(f"Error: Invalid immediate value '{splitLine.group(IMMGROUP)}' on line {inpLineNum}: \n {line}")
        elif (tempImmMatch := re.search(r'^(-?\d+)', splitLine.group(IMMGROUP))):   # Immediate is integer
            immValue = int(tempImmMatch.group(1))
        else: # Immediate is label, check dictionary
            try: 
                immVale = int(immValue)
            except ValueError:   # Immediate is label, check dictionary
                if not immValue[0].isalpha(): 
                    raise ValueError(f"Error: Invalid immediate label '{immValue}' on line {inpLineNum}:\n {line}")
                dictVal = labelDict.get(immValue, None)
                logging.debug("dictval: " + str(dictVal))
                if dictVal is None:     # Label not yet defined, add to reference queue
                    logging.debug("Reached undefined label immediate: ")
                    logging.debug(structure[3])
                    labelReferencedQueue.append([immValue, lineNumber,  BitArray(outputBits), structure[3], inpLineNum])
                    logging.debug(outputBits.bin) 
                    completedInstructions.append(None)  # Add empty instruction to list, should be filled at the end 
                    lineNumber += 1 # Line written, increase line number count
                    continue 
                else:
                    immValue = dictVal
        
        outputBits.append(BitArray(int=immValue, length=7))
    # reg, imm(reg) instruction
    elif structure[0] == REGIMMREG:
        logging.debug("REGIMMREG") 
        logging.debug(splitLine.group(REG1).replace(" ", "")) 
        logging.debug(splitLine.group(MEM))
        logging.debug(re.search(r'\$(\d)', splitLine.group(REG1).replace(" ", "")).group(1))
        try: 
            regDst = int(re.search(r'\$(\d)', splitLine.group(REG1).replace(" ", "")).group(1))   # Get register numbers from split line
            memMatch = re.search(r'(-?\d+|\w+)\(\$(\d)\)', splitLine.group(MEM).replace(" ", "") )
            immValue = memMatch.group(1)
            regAdd = int(memMatch.group(2))
        except (AttributeError, TypeError): 
            if splitLine.group(REG1) is None or splitLine.group(MEM) is None:
                raise ValueError(f"Error: Missing register or memory operand on line {inpLineNum}:\n {line}")
            else:
                raise ValueError(f"Error: Invalid register or memory operand on line {inpLineNum}:\n {line}")
        logging.debug(memMatch.groups())
        # except AttributeError:
        if regAdd is None or '': 
            raise ValueError(f"Error: Invalid register '{splitLine.group(REG1)}' on line {inpLineNum}: \n {line}")
        outputBits.append(BitArray(uint=regAdd, length=3))
        outputBits.append(BitArray(uint=regDst, length=3))
        logging.debug(regAdd) 
        logging.debug(immValue)
        #     raise ValueError(f"Error: Invalid memory reference '{splitLine.group(MEM)}' on line {inpLineNum}")
        try:    # Check if imm value is integer 
            immValue = int(immValue)
        except ValueError:  # Immediate is label, check dictionary
            if not immValue[0].isalpha(): 
                raise ValueError(f"Error: Invalid immediate label '{immValue}' on line {inpLineNum}:\n {line}")
            dictVal = labelDict.get(immValue, None)
            logging.debug("dictval: " + str(dictVal))
            if dictVal is None:     # Label not yet defined, add to reference queue
                logging.debug("Reached undefined label immediate")
                labelReferencedQueue.append([immValue, lineNumber, BitArray(outputBits), structure[3], inpLineNum])
                logging.debug(outputBits.bin) 
                completedInstructions.append(None)  # Add empty instruction to list, should be filled at the end 
                lineNumber += 1 # Line written, increase line number count
                continue 
            else:   # Get label value from dictionary
                immValue = dictVal
        logging.debug("regAdd: " + str(regAdd))
        outputBits.append(BitArray(int=immValue, length=7))
    # one register instruction
    elif structure[0] == ONEREG:
        logging.debug("ONEREG")
        logging.debug(splitLine.group(REG1)) 
        try: 
            regA = int(re.search(r'\$(\d)', splitLine.group(REG1).replace(" ", "")).group(1))   # Get register numbers from split line
        except (AttributeError, TypeError): 
            raise ValueError(f"Error: Invalid register on line '{inpLineNum}' \n {line}")
        outputBits.append(BitArray(uint=regA, length=3))    # Append reg bits
        outputBits.append(structure[3])  # Append empty and funct bits 
    # immediate only instruction
    elif structure[0] == IMM:
        logging.debug("IMM")
        try: 
            immValue = splitLine.group(IMMGROUP).strip()
        except TypeError: 
            raise ValueError(f"Error: Missing immediate operand on line {inpLineNum}:\n {line}") 
        if (re.search(r'^\$', immValue)):  # If immediate is register raise error
            raise ValueError(f"Error: Immediate value '{immValue}' is a register on line {inpLineNum}:\n {line}")
        try: 
            tempImmMatch = re.search(r'^(-?\d+)', immValue)   # Immediate is integer
            immValue = int(tempImmMatch.group(1))
        except (ValueError, AttributeError): # Immediate is label, check dictionary
            if not immValue[0].isalpha(): #Valid label format 
                raise ValueError(f"Error: Invalid immediate label '{immValue}' on line {inpLineNum}:\n {line}")
            dictVal = labelDict.get(immValue, None)
            logging.debug("dictval: " + str(dictVal))
            if dictVal is None:     # Label not yet defined, add to reference queue
                labelReferencedQueue.append([immValue, lineNumber,  BitArray(outputBits), structure[3], inpLineNum])
                logging.debug(outputBits.bin) 
                completedInstructions.append(None)  # Add empty instruction to list, should be filled at the end 
                lineNumber += 1 # Line written, increase line number count
                continue 
            else:
                immValue = dictVal
        outputBits.append(BitArray(uint=immValue, length=13))

    # movi 
    elif structure[0] == REGIMM:
        logging.debug("REGIMM")
        try: 
            regDst = int(re.search(r'\$(\d)', splitLine.group(REG1)).group(1))
            immValue = splitLine.group(IMMGROUP).strip()
        except TypeError: 
            raise ValueError(f"Error: Missing register or immediate operand on line {inpLineNum}:\n {line}")
        
        outputBits.append(BitArray(uint=regDst, length=3))
        outputBits.append(BitArray(uint=0, length=3))
        
        # Check if immediate is a register (error)
        if re.search(r'^\$', immValue):
            raise ValueError(f"Error: Invalid immediate value '{immValue}' on line {inpLineNum}: \n {line}")
        
        # Try to parse as integer
        try:
            immValue = int(immValue)
            outputBits.append(BitArray(int=immValue, length=7))
        except ValueError:
            # It's a label
            if not immValue[0].isalpha(): 
                raise ValueError(f"Error: Invalid immediate label '{immValue}' on line {inpLineNum}:\n {line}")
            
            dictVal = labelDict.get(immValue, None)
            if dictVal is None:
                labelReferencedQueue.append([immValue, lineNumber, BitArray(outputBits), structure[3], inpLineNum])
                completedInstructions.append(None)
                lineNumber += 1
                continue
            else:
                immValue = dictVal
                outputBits.append(BitArray(int=immValue, length=7))
        outputBits.append(BitArray(int=immValue, length=7))
    elif structure[0] == NOP:
        pass    # No operation, outputBits already set to zero
    # Halt = jump to self
    elif structure[0] == HALT:
        logging.debug("HALT")
        outputBits.append(BitArray(uint=lineNumber, length=13))  # HALT is jump to self
    # Fill 
    elif structure[0] == FILL:
        logging.debug("FILL")
        try: 
            immValue = splitLine.group(IMMGROUP).strip()
        except TypeError: 
            raise ValueError(f"Error: Missing immediate operand on line {inpLineNum}:\n {line}") 
        if (re.search(r'^\$', immValue)):  # If immediate is register raise error
            raise ValueError(f"Error: Immediate value '{immValue}' is a register on line {inpLineNum}:\n {line}")
        try: 
            tempImmMatch = re.search(r'^(-?\d+)', immValue)   # Immediate is integer
            immValue = int(tempImmMatch.group(1))
            outputBits.append(BitArray(int=immValue, length=16))
        except (ValueError, AttributeError): # Immediate is label, check dictionary
            if not immValue[0].isalpha(): #Valid label format 
                raise ValueError(f"Error: Invalid immediate label '{immValue}' on line {inpLineNum}:\n {line}")
            dictVal = labelDict.get(immValue, None)
            logging.debug("dictval: " + str(dictVal))
            if dictVal is None:     # Label not yet defined, add to reference queue
                labelReferencedQueue.append([immValue, lineNumber,  BitArray(outputBits), 16, inpLineNum])
                logging.debug(outputBits.bin) 
                completedInstructions.append(None)  # Add empty instruction to list, should be filled at the end 
                lineNumber += 1 # Line written, increase line number count
                continue 
            else:
                immValue = dictVal
    else: 
        raise ValueError(f"Error: Unknown instruction type for opcode '{splitLine.group(OP)}' on line {inpLineNum}: \n {line}")
    completedInstructions.append(outputBits)  # Add completed instruction to list at index of line number

    lineNumber += 1 # Line written, increase line number count
    logging.info(outputBits.bin)  # Print output bits in binary format
    
print("Input file lines: " + str(inpLineNum) + ", Output instructions: " + str(lineNumber))


# Instruction Format:
# [label - string :] opticode, $reg, $reg, immediate (int or label)
# or argument of memory reference: immediate($reg)

# INFO DEBUG: Print label references and dictionary before resolution
if logging.getLogger().isEnabledFor(logging.INFO):
    logging.info("\nResolving label references...\n")
    logging.info("Queue size: " + str(len(labelReferencedQueue)))
    logging.info("Queue: {")
    queueString = "" 
    for element in labelReferencedQueue:
        queueString += str(element) + "\n" 
    logging.info(f"{queueString} }}")
    logging.info("Dictionary: " )
    for element in labelDict: 
        logging.info(element, ": ", labelDict[element])

# Resolve Label References
for line in labelReferencedQueue:
    label = line[0]
    lineNum = line[1]
    outputBits = line[2]
    inpLineNum = line[4]
    dictVal = labelDict.get(label)
    if dictVal is None:
        raise ValueError(f"Error: Undefined label reference '{label}' on line {inpLineNum}: \n {line}")
    else:
        outputBits.append(BitArray(uint=dictVal, length=line[3]))
    completedInstructions[lineNum] = outputBits  # Update completed instruction with resolved label value
    logging.info(f"{lineNum}: {outputBits.bin}")

# PRINT FINAL OUTPUT 
print("\nFinal Completed Instructions: \n")
for i, instruction in enumerate(completedInstructions):
    print(f"{i}: {instruction.bin}")

# CLOSE READ FILE  
file.close()
logging.info("Read File Closed") 

# OPEN WRITE FILE 
if args.output_file:    # With output file arg, open/create specified file for writing 
    try: 
        output_file = open(args.output_file, 'wb')  # Open output file for writing in binary mode
    except OSError:
        raise OSError(f"Error: Unable to open/create specified output file '{args.output_file}' for writing")
else:       #  If no output file specified, create file name for writing 
    try: 
        output_file = open('out.bin', 'wbx') 
    except FileExistsError: # If output file already exists, create new file with incremented number until unique name found
        fileCount = 1
        while True: 
            try: 
                output_file = open('out (%d).bin' % fileCount, 'wbx')
                break
            except FileExistsError:
                fileCount += 1

fileName = output_file.name
logging.info(f"Output file opened for writing: {fileName}")


try: 
    # WRITE OUTPUT TO FILE
    for instruction in completedInstructions:
        output_file.write(instruction.bytes) 
    print (f"\nOutput written to file '{fileName}'")
except OSError:
    output_file.close()
    raise OSError(f"Error: Unable to write to output file '{fileName}'")

# CLOSE WRITE FILE
output_file.close()
logging.info("Output file closed")