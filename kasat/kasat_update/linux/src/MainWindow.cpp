#include "MainWindow.h"
#include "DrawWidget.h"
#include "DrawWidget3D.h"
#include "DrawBundleWidget.h"
#include "DrawProjectiveBundleWidget.h"
#include "Worker.h"
#include <QWidget>
#include <QGridLayout>
#include <QHBoxLayout>
#include <QVBoxLayout>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QDoubleValidator>
#include <QIntValidator>
#include <QElapsedTimer>
#include <QString>
#include <QThread>
#include <QApplication>
#include <QComboBox>
#include <QStackedWidget>
#include <QScrollArea>
#include <QStatusBar>
#include "main.h"

MainWindow::MainWindow(QWidget* parent) : QMainWindow(parent) {
    buildUi();
}

void MainWindow::onToggleBundle() {
    int currentIndex = canvasStack->currentIndex();
    if (currentIndex != 2) {
        canvasStack->setCurrentIndex(2);
        buttonToggleBundle->setText("2D вид");
        canvasBundle->autoFit();
        canvasBundle->update();
    } else {
        canvasStack->setCurrentIndex(0);
        buttonToggleBundle->setText("P^1 вид");
        canvas->update();
    }
}

void MainWindow::onToggleProjectiveBundle() {
    int currentIndex = canvasStack->currentIndex();
    if (currentIndex != 3) {
        canvasStack->setCurrentIndex(3);
        buttonToggleProjectiveBundle->setText("2D вид");
        canvasProjectiveBundle->updateVisualization();
        canvasProjectiveBundle->autoFit();
        canvasProjectiveBundle->update();
    } else {
        canvasStack->setCurrentIndex(0);
        buttonToggleProjectiveBundle->setText("ЦРМ в расслоении");
        canvas->update();
    }
}

void MainWindow::onCheckInvariance() {
    if (main::amount == 0) {
        labelTime->setText("Сначала постройте цепно-рекуррентное множество!");
        return;
    }
    QThread* thread = new QThread(this);
    Worker* worker = new Worker();
    worker->moveToThread(thread);
    connect(thread, &QThread::started, worker, [=]() {
        QElapsedTimer t; t.start();
        main::computeInvarianceReport();
        double secs = t.elapsed() / 1000.0;
        emit worker->finished(secs, main::amount);
    });
    connect(worker, &Worker::finished, this, [=](double secs, int amount){
        labelTime->setText(QString("Проверка инвариантности: %1 сек").arg(secs, 0, 'f', 3));
        labelSpectrum->setText(QString::fromStdString(main::invariance_report));
        canvas->update();
        canvasBundle->update();
        canvasProjectiveBundle->updateVisualization();
        thread->quit();
    });
    connect(thread, &QThread::finished, worker, &QObject::deleteLater);
    connect(thread, &QThread::finished, thread, &QObject::deleteLater);
    thread->start();
}
void MainWindow::buildUi() {
    QWidget* central = new QWidget(this);
    setCentralWidget(central);

    // Apply light palette to the window and central widget
    QPalette lightPal;
    lightPal.setColor(QPalette::Window, QColor(255, 255, 255));
    lightPal.setColor(QPalette::Base, QColor(255, 255, 255));
    lightPal.setColor(QPalette::AlternateBase, QColor(245, 245, 245));
    lightPal.setColor(QPalette::Text, QColor(0, 0, 0));
    lightPal.setColor(QPalette::WindowText, QColor(0, 0, 0));
    lightPal.setColor(QPalette::Button, QColor(240, 240, 240));
    lightPal.setColor(QPalette::ButtonText, QColor(0, 0, 0));
    lightPal.setColor(QPalette::Highlight, QColor(76, 139, 245));
    lightPal.setColor(QPalette::HighlightedText, QColor(255, 255, 255));
    this->setPalette(lightPal);
    central->setPalette(lightPal);

    canvas = new DrawWidget(this);
    canvas3D = new DrawWidget3D(this);
    canvasBundle = new DrawBundleWidget(this);
    canvasProjectiveBundle = new DrawProjectiveBundleWidget(this);
    
    canvasStack = new QStackedWidget(this);
    canvasStack->addWidget(canvas);      // Index 0: 2D view
    canvasStack->addWidget(canvas3D);    // Index 1: 3D view
    canvasStack->addWidget(canvasBundle);// Index 2: Bundle view (P^1 charts)
    canvasStack->addWidget(canvasProjectiveBundle); // Index 3: Projective bundle visualization
    canvasStack->setCurrentIndex(0);     // Start with 2D view

    comboMap = new QComboBox(this);
    comboMap->addItem("Julia", static_cast<int>(main::MapType::Julia));
    comboMap->addItem("Ikeda", static_cast<int>(main::MapType::Ikeda));
    comboMap->addItem("Custom", static_cast<int>(main::MapType::Custom));
    comboMap->addItem("Projective", static_cast<int>(main::MapType::Projective));
    connect(comboMap, qOverload<int>(&QComboBox::currentIndexChanged), this, &MainWindow::onMapChanged);

    editA = new QLineEdit("0", this);
    editB = new QLineEdit("-0.8", this);

    editAlpha = new QLineEdit("0.9", this);
    editBeta = new QLineEdit("0.9", this);
    editR = new QLineEdit("1.0", this);
    
    // Custom equation fields
    editCustomP1 = new QLineEdit("0.0", this);
    editCustomP2 = new QLineEdit("0.0", this);
    editCustomP3 = new QLineEdit("0.0", this);
    editCustomP4 = new QLineEdit("0.0", this);
    editCustomX = new QLineEdit("x*x - y*y + p1", this);
    editCustomY = new QLineEdit("2*x*y + p2", this);

    editXMin = new QLineEdit("-1.5", this);
    editXMax = new QLineEdit("1.5", this);
    editYMin = new QLineEdit("-1.5", this);
    editYMax = new QLineEdit("1.5", this);
    editN = new QLineEdit("8", this);

    auto dv = new QDoubleValidator(this);
    dv->setLocale(QLocale::C);
    for (QLineEdit* e : {editA, editB, editAlpha, editBeta, editR, editCustomP1, editCustomP2, editCustomP3, editCustomP4, editXMin, editXMax, editYMin, editYMax}) e->setValidator(dv);
    
    // Initialize projective matrix editors (3x3 identity matrix by default)
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) {
            editProjMatrix[i][j] = new QLineEdit(QString::number(i == j ? 1.0 : 0.0), this);
            editProjMatrix[i][j]->setValidator(dv);
        }
    }
    editN->setValidator(new QIntValidator(1, 1000, this));

    QPushButton* runBtn = new QPushButton("Выполнить", this);
    QPushButton* moreBtn = new QPushButton("Итерировать еще", this);
    buttonComputeMeasure = new QPushButton("Вычислить меру", this);
    buttonComputeSpectrum = new QPushButton("Вычислить спектр", this);
    buttonToggleDisplay = new QPushButton("Переключить вид", this);
    buttonToggle3D = new QPushButton("3D вид", this);
    buttonToggleBundle = new QPushButton("P^1 вид", this);
    buttonToggleProjectiveBundle = new QPushButton("ЦРМ в расслоении", this);
    buttonCheckInv = new QPushButton("Проверить инвариантность", this);

    labelTime = new QLabel("Время работы программы:", this);
    labelAmount = new QLabel("", this);
    labelEntropy = new QLabel("", this);
    labelLambda = new QLabel("", this);
    labelSpectrum = new QLabel("", this);
    labelSpectrum->setWordWrap(true);
    labelSpectrum->setAlignment(Qt::AlignLeft | Qt::AlignTop);
    labelSpectrum->setTextInteractionFlags(Qt::TextSelectableByMouse);
    labelSpectrum->setStyleSheet("QLabel { color: black; background: transparent; }");
    labelSpectrum->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
    labelSpectrum->setMinimumHeight(180);

    connect(runBtn, &QPushButton::clicked, this, &MainWindow::onRun);
    connect(moreBtn, &QPushButton::clicked, this, &MainWindow::onMore);
    connect(buttonComputeMeasure, &QPushButton::clicked, this, &MainWindow::onComputeMeasure);
    connect(buttonComputeSpectrum, &QPushButton::clicked, this, &MainWindow::onComputeSpectrum);
    connect(buttonToggleDisplay, &QPushButton::clicked, this, &MainWindow::onToggleDisplayMode);
    connect(buttonToggle3D, &QPushButton::clicked, this, &MainWindow::onToggle3D);
    connect(buttonToggleBundle, &QPushButton::clicked, this, &MainWindow::onToggleBundle);
    connect(buttonToggleProjectiveBundle, &QPushButton::clicked, this, &MainWindow::onToggleProjectiveBundle);
    connect(buttonCheckInv, &QPushButton::clicked, this, &MainWindow::onCheckInvariance);

    QGridLayout* form = new QGridLayout();
    int r = 0;
    form->addWidget(new QLabel("Map", this), r, 0); form->addWidget(comboMap, r++, 1);
    // Julia description and params
    labelJuliaDesc = new QLabel("(x, y) -> (x² - y² + a, 2xy + b)", this);
    form->addWidget(labelJuliaDesc, r++, 0, 1, 4);
    form->addWidget(new QLabel("a", this), r, 0); form->addWidget(editA, r++, 1);
    form->addWidget(new QLabel("b", this), r, 0); form->addWidget(editB, r++, 1);
    // Ikeda params
    labelIkedaParams = new QLabel("Ikeda parameters", this);
    form->addWidget(labelIkedaParams, r++, 0, 1, 4);
    form->addWidget(new QLabel("alpha", this), r, 0); form->addWidget(editAlpha, r++, 1);
    form->addWidget(new QLabel("beta", this), r, 0); form->addWidget(editBeta, r++, 1);
    form->addWidget(new QLabel("R", this), r, 0); form->addWidget(editR, r++, 1);
    
    // Custom equation section
    form->addWidget(new QLabel("Custom Equations", this), r++, 0, 1, 4);
    form->addWidget(new QLabel("(x, y) -> (f(x,y), g(x,y))", this), r++, 0, 1, 4);
    form->addWidget(new QLabel("p1", this), r, 0); form->addWidget(editCustomP1, r++, 1);
    form->addWidget(new QLabel("p2", this), r, 0); form->addWidget(editCustomP2, r++, 1);
    form->addWidget(new QLabel("p3", this), r, 0); form->addWidget(editCustomP3, r++, 1);
    form->addWidget(new QLabel("p4", this), r, 0); form->addWidget(editCustomP4, r++, 1);
    form->addWidget(new QLabel("f(x,y)=", this), r, 0); form->addWidget(editCustomX, r++, 1);
    form->addWidget(new QLabel("g(x,y)=", this), r, 0); form->addWidget(editCustomY, r++, 1);
    
    // Projective transformation section
    labelProjectiveSection = new QLabel("Projective Matrix 3x3", this);
    form->addWidget(labelProjectiveSection, r++, 0, 1, 4);
    for (int i = 0; i < 3; i++) {
        QHBoxLayout* rowLayout = new QHBoxLayout();
        for (int j = 0; j < 3; j++) {
            rowLayout->addWidget(editProjMatrix[i][j]);
        }
        QWidget* rowWidget = new QWidget(this);
        rowWidget->setLayout(rowLayout);
        widgetProjMatrixRows[i] = rowWidget;
        form->addWidget(rowWidget, r++, 0, 1, 4);
    }

    form->addWidget(new QLabel("x min", this), r, 0); form->addWidget(editXMin, r, 1);
    form->addWidget(new QLabel("x max", this), r++, 2); form->addWidget(editXMax, r-1, 3);
    form->addWidget(new QLabel("y min", this), r, 0); form->addWidget(editYMin, r, 1);
    form->addWidget(new QLabel("y max", this), r++, 2); form->addWidget(editYMax, r-1, 3);
    form->addWidget(new QLabel("Количество итераций", this), r, 0); form->addWidget(editN, r++, 1);
    
    // Measure computation section
    form->addWidget(new QLabel("Инвариантная мера", this), r++, 0, 1, 4);
    editEpsilon = new QLineEdit("1e-6", this);
    editMaxIter = new QLineEdit("1000", this);
    editEpsilon->setValidator(dv);
    editMaxIter->setValidator(new QIntValidator(1, 10000, this));
    form->addWidget(new QLabel("Точность (epsilon)", this), r, 0); form->addWidget(editEpsilon, r++, 1);
    form->addWidget(new QLabel("Макс. итераций", this), r, 0); form->addWidget(editMaxIter, r++, 1);
    
    // Averaging spectrum section
    form->addWidget(new QLabel("Спектр усреднения", this), r++, 0, 1, 4);
    editObservable = new QLineEdit("x*x - y*y", this);
    form->addWidget(new QLabel("Функция оснащения φ(x,y)=", this), r, 0); form->addWidget(editObservable, r++, 1);

    QHBoxLayout* buttons = new QHBoxLayout();
    buttons->addWidget(runBtn);
    buttons->addWidget(moreBtn);
    buttons->addWidget(buttonComputeMeasure);
    buttons->addWidget(buttonComputeSpectrum);
    buttons->addWidget(buttonToggleDisplay);
    buttons->addWidget(buttonToggle3D);
    buttons->addWidget(buttonToggleBundle);
    buttons->addWidget(buttonToggleProjectiveBundle);
    buttons->addWidget(buttonCheckInv);

    QVBoxLayout* left = new QVBoxLayout();
    left->addLayout(form);
    left->addLayout(buttons);
    left->addWidget(labelTime);
    left->addWidget(labelAmount);
    left->addWidget(labelEntropy);
    left->addWidget(labelLambda);
    left->addWidget(labelSpectrum);
    left->addStretch();

    // Add a small spacer to ensure status bar is always visible
    QWidget* statusSpacer = new QWidget(this);
    statusSpacer->setFixedHeight(20);
    left->addWidget(statusSpacer);

    QHBoxLayout* root = new QHBoxLayout(central);
    root->addLayout(left, 0);
    root->addWidget(canvasStack, 1);

    setWindowTitle("Цепно-рекуррентное множество (Linux)");
    // Ensure window fits within screen and allows unlimited dragging
    resize(960, 720);
    setMinimumSize(800, 600);
    setWindowFlags(Qt::Window | Qt::CustomizeWindowHint | Qt::WindowTitleHint | Qt::WindowCloseButtonHint | Qt::WindowMinimizeButtonHint | Qt::WindowMaximizeButtonHint);

    // Create status bar to provide bottom grip area for moving the window
    QStatusBar* sb = statusBar();
    sb->showMessage("Готово"); // You can customize this message or leave it empty

    onMapChanged(comboMap->currentIndex());
}

double MainWindow::readDouble(QLineEdit* edit) const {
    QString s = edit->text();
    s.replace(",", ".");
    return s.toDouble();
}

void MainWindow::onMapChanged(int idx) {
    auto mt = static_cast<main::MapType>(comboMap->itemData(idx).toInt());
    bool isJulia = (mt == main::MapType::Julia);
    bool isIkeda = (mt == main::MapType::Ikeda);
    bool isCustom = (mt == main::MapType::Custom);
    bool isProjective = (mt == main::MapType::Projective);
    
    // Julia section visibility
    labelJuliaDesc->setVisible(isJulia);
    editA->setVisible(isJulia);
    editB->setVisible(isJulia);
    // Ikeda section visibility
    labelIkedaParams->setVisible(isIkeda);
    editAlpha->setVisible(isIkeda);
    editBeta->setVisible(isIkeda);
    editR->setVisible(isIkeda);
    // Custom section visibility
    editCustomP1->setVisible(isCustom);
    editCustomP2->setVisible(isCustom);
    editCustomP3->setVisible(isCustom);
    editCustomP4->setVisible(isCustom);
    editCustomX->setVisible(isCustom);
    editCustomY->setVisible(isCustom);
    // Projective section visibility
    labelProjectiveSection->setVisible(isProjective);
    for (int i = 0; i < 3; i++) {
        widgetProjMatrixRows[i]->setVisible(isProjective);
    }
    
    // Enable/disable as before (optional, could be omitted if hidden)
    editA->setEnabled(isJulia);
    editB->setEnabled(isJulia);
    editAlpha->setEnabled(isIkeda);
    editBeta->setEnabled(isIkeda);
    editR->setEnabled(isIkeda);
    
    editCustomP1->setEnabled(isCustom);
    editCustomP2->setEnabled(isCustom);
    editCustomP3->setEnabled(isCustom);
    editCustomP4->setEnabled(isCustom);
    editCustomX->setEnabled(isCustom);
    editCustomY->setEnabled(isCustom);
    
    // Enable/disable projective matrix editors
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) {
            editProjMatrix[i][j]->setEnabled(isProjective);
        }
    }
    
    // For projective space, disable x/y bounds (they're fixed to [-1,1])
    editXMin->setEnabled(!isProjective);
    editXMax->setEnabled(!isProjective);
    editYMin->setEnabled(!isProjective);
    editYMax->setEnabled(!isProjective);
}

void MainWindow::onRun() {
    for (QLineEdit* e : {editA, editB, editAlpha, editBeta, editR, editCustomP1, editCustomP2, editCustomP3, editCustomP4, editXMin, editXMax, editYMin, editYMax, editN}) e->clearFocus();
    qApp->processEvents();

    auto mt = static_cast<main::MapType>(comboMap->currentData().toInt());

    double a = readDouble(editA);
    double b = readDouble(editB);
    double alpha = readDouble(editAlpha);
    double beta = readDouble(editBeta);
    double R = readDouble(editR);
    double custom_p1 = readDouble(editCustomP1);
    double custom_p2 = readDouble(editCustomP2);
    double custom_p3 = readDouble(editCustomP3);
    double custom_p4 = readDouble(editCustomP4);
    double xmin = readDouble(editXMin);
    double xmax = readDouble(editXMax);
    double ymin = readDouble(editYMin);
    double ymax = readDouble(editYMax);
    int n = editN->text().toInt();

    labelTime->setText("Выполняется...");

    QThread* thread = new QThread(this);
    Worker* worker = new Worker();
    worker->moveToThread(thread);
    connect(thread, &QThread::started, worker, [=]() {
        main::measure_computed = false; // Reset measure when computing new set
        main::spectrum_computed = false; // Reset spectrum when computing new set
        main::currentMap = mt;
        if (mt == main::MapType::Julia) {
            main::a = a; main::b = b;
        } else if (mt == main::MapType::Ikeda) {
            main::alpha = alpha; main::beta = beta; main::R = R;
        } else if (mt == main::MapType::Custom) {
            main::custom_p1 = custom_p1;
            main::custom_p2 = custom_p2;
            main::custom_p3 = custom_p3;
            main::custom_p4 = custom_p4;
            main::custom_equation_x = editCustomX->text().toStdString();
            main::custom_equation_y = editCustomY->text().toStdString();
        } else if (mt == main::MapType::Projective) {
            // Read projective matrix
            for (int i = 0; i < 3; i++) {
                for (int j = 0; j < 3; j++) {
                    main::projective_matrix[i][j] = readDouble(editProjMatrix[i][j]);
                }
            }
            // For projective space, bounds are fixed to [-1,1]
            // Pass fixed bounds to worker
            worker->runInitial(-1.0, 1.0, -1.0, 1.0, n);
            return; // Early return to avoid setting bounds again
        }
        worker->runInitial(xmin, xmax, ymin, ymax, n);
    });
    connect(worker, &Worker::finished, this, [=](double secs, int amount){
        labelTime->setText(QString("Время работы программы: %1 сек").arg(secs, 0, 'f', 3));
        labelAmount->setText(QString("Количество ячеек: %1").arg(amount));
        labelEntropy->setText(""); // Clear entropy when computing new set
        labelLambda->setText("");
        labelSpectrum->setText(""); // Clear spectrum when computing new set
        canvas->autoFit();
        canvas3D->autoFit();
        canvas->setDisplayMode(false); // Reset to normal display
        canvas->update();
        canvas3D->update();
        thread->quit();
    });
    connect(thread, &QThread::finished, worker, &QObject::deleteLater);
    connect(thread, &QThread::finished, thread, &QObject::deleteLater);
    thread->start();
}

void MainWindow::onComputeSpectrum() {
    if (main::amount == 0) {
        labelTime->setText("Сначала постройте цепно-рекуррентное множество!");
        return;
    }
    
    // Update observable function
    main::custom_observable = editObservable->text().toStdString();
    
    labelTime->setText("Вычисляется спектр усреднения...");
    labelSpectrum->setText("");
    qApp->processEvents();
    
    QThread* thread = new QThread(this);
    Worker* worker = new Worker();
    worker->moveToThread(thread);
    connect(thread, &QThread::started, worker, [=]() {
        QElapsedTimer t; t.start();
        main::computeAveragingSpectrum();
        double secs = t.elapsed() / 1000.0;
        emit worker->finished(secs, main::amount);
    });
    connect(worker, &Worker::finished, this, [=](double secs, int amount){
        labelTime->setText(QString("Спектр вычислен за %1 сек").arg(secs, 0, 'f', 3));
        labelAmount->setText(QString("Количество ячеек: %1").arg(amount));
        if (main::spectrum_computed && !main::spectrum_intervals.empty()) {
            QString spectrumText = "Спектр усреднения:\n";
            for (size_t i = 0; i < main::spectrum_intervals.size(); i++) {
                spectrumText += QString("SCC %1: [%2, %3]\n")
                    .arg(i + 1)
                    .arg(main::spectrum_intervals[i].first, 0, 'f', 6)
                    .arg(main::spectrum_intervals[i].second, 0, 'f', 6);
            }
            labelSpectrum->setText(spectrumText);
        } else {
            labelSpectrum->setText("Спектр не найден");
        }
        canvas->update();
        canvas3D->update();
        thread->quit();
    });
    connect(thread, &QThread::finished, worker, &QObject::deleteLater);
    connect(thread, &QThread::finished, thread, &QObject::deleteLater);
    thread->start();
}

void MainWindow::onComputeMeasure() {
    if (main::amount == 0) {
        labelTime->setText("Сначала постройте цепно-рекуррентное множество!");
        return;
    }
    
    double epsilon = readDouble(editEpsilon);
    int maxIter = editMaxIter->text().toInt();
    
    labelTime->setText("Вычисляется инвариантная мера...");
    qApp->processEvents();
    
    QThread* thread = new QThread(this);
    Worker* worker = new Worker();
    worker->moveToThread(thread);
    connect(thread, &QThread::started, worker, [=]() {
        QElapsedTimer t; t.start();
        main::computeInvariantMeasure(epsilon, maxIter);
        double secs = t.elapsed() / 1000.0;
        emit worker->finished(secs, main::amount);
    });
    connect(worker, &Worker::finished, this, [=](double secs, int amount){
        labelTime->setText(QString("Мера вычислена за %1 сек").arg(secs, 0, 'f', 3));
        labelAmount->setText(QString("Количество ячеек: %1").arg(amount));
        if (main::measure_computed) {
            labelEntropy->setText(QString("Энтропия: %1").arg(main::measure_entropy, 0, 'f', 6));
            labelLambda->setText(QString("Макс. собственное число λ: %1").arg(main::lambda_max, 0, 'f', 6));
        }
        canvas->setDisplayMode(true); // Switch to measure display
        canvas->update();
        canvas3D->update(); // Update 3D view as well
        thread->quit();
    });
    connect(thread, &QThread::finished, worker, &QObject::deleteLater);
    connect(thread, &QThread::finished, thread, &QObject::deleteLater);
    thread->start();
}

void MainWindow::onToggle3D() {
    int currentIndex = canvasStack->currentIndex();
    if (currentIndex == 0) {
        // Switch to 3D
        canvasStack->setCurrentIndex(1);
        buttonToggle3D->setText("2D вид");
        canvas3D->autoFit();
        canvas3D->update();
    } else {
        // Switch to 2D
        canvasStack->setCurrentIndex(0);
        buttonToggle3D->setText("3D вид");
        canvas->update();
    }
}

void MainWindow::onToggleDisplayMode() {
    static bool showMeasure = false;
    showMeasure = !showMeasure;
    canvas->setDisplayMode(showMeasure);
    canvas->update();
    canvas3D->update(); // Update 3D view as well
    
    if (showMeasure) {
        buttonToggleDisplay->setText("Показать ЦРМ");
    } else {
        buttonToggleDisplay->setText("Показать меру");
    }
}

void MainWindow::onMore() {
    labelTime->setText("Выполняется...");

    QThread* thread = new QThread(this);
    Worker* worker = new Worker();
    worker->moveToThread(thread);
    connect(thread, &QThread::started, worker, [=]() { 
        main::measure_computed = false; // Reset measure when iterating more
        main::spectrum_computed = false; // Reset spectrum when iterating more
        worker->runMore(++main::MAX_ITER); 
    });
    connect(worker, &Worker::finished, this, [=](double secs, int amount){
        labelTime->setText(QString("Время работы программы: %1 сек").arg(secs, 0, 'f', 3));
        labelAmount->setText(QString("Количество ячеек: %1").arg(amount));
        labelEntropy->setText(""); // Clear entropy when computing new set
        labelLambda->setText("");
        labelSpectrum->setText(""); // Clear spectrum when computing new set
        canvas->autoFit();
        canvas3D->autoFit();
        canvas->setDisplayMode(false); // Reset to normal display
        canvas->update();
        canvas3D->update();
        thread->quit();
    });
    connect(thread, &QThread::finished, worker, &QObject::deleteLater);
    connect(thread, &QThread::finished, thread, &QObject::deleteLater);
    thread->start();
}

