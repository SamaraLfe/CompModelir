#!/bin/bash

# Скрипт для сборки Linux версии

echo "Сборка Linux версии..."

cd linux

# Очистка предыдущей сборки
if [ -d "build" ]; then
    echo "Удаление предыдущей сборки..."
    rm -rf build
fi

# Создание директории сборки
mkdir build
cd build

# Конфигурация CMake
echo "Конфигурация CMake..."
cmake ..

# Сборка
echo "Сборка проекта..."
make

if [ $? -eq 0 ]; then
    echo "Сборка успешно завершена!"
    echo "Запуск приложения..."
    ./chain_recurrent_linux
else
    echo "Ошибка сборки!"
    exit 1
fi
