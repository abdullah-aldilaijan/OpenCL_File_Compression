cd /c/oclzip_collections/OpenCL_File_Compression
export MATRIX_GPU="NVIDIA GeForce RTX 5060 Laptop GPU" MATRIX_IGPU= PYTHONIOENCODING=utf-8
python -I -u bench/collections_matrix.py build/oclzip.exe 'C:\EXPERIMENT' 'C:\oclzip_collections\out'
