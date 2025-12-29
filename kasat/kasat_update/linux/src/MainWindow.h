#pragma once
#include <QMainWindow>

class QLineEdit;
class QLabel;
class QPushButton;
class QComboBox;
class QStackedWidget;
class DrawWidget;
class DrawWidget3D;
class DrawBundleWidget;
class DrawProjectiveBundleWidget;

class MainWindow : public QMainWindow {
    Q_OBJECT
public:
    explicit MainWindow(QWidget* parent = nullptr);

private slots:
    void onRun();
    void onMore();
    void onMapChanged(int idx);
    void onComputeMeasure();
    void onComputeSpectrum();
    void onToggleDisplayMode();
    void onToggle3D();
    void onToggleBundle();
    void onToggleProjectiveBundle();
    void onCheckInvariance();

private:
    void buildUi();
    double readDouble(QLineEdit* edit) const;

private:
    // Common
    QLineEdit* editXMin;
    QLineEdit* editXMax;
    QLineEdit* editYMin;
    QLineEdit* editYMax;
    QLineEdit* editN;
    QLabel* labelTime;
    QLabel* labelAmount;
    QLabel* labelEntropy;
    QLabel* labelLambda;
    QLabel* labelSpectrum;
    DrawWidget* canvas;
    DrawWidget3D* canvas3D;
    DrawBundleWidget* canvasBundle;
    DrawProjectiveBundleWidget* canvasProjectiveBundle;
    QStackedWidget* canvasStack;
    QComboBox* comboMap;

    // Julia
    QLineEdit* editA;
    QLineEdit* editB;
    QLabel* labelJuliaDesc;

    // Ikeda
    QLineEdit* editAlpha;
    QLineEdit* editBeta;
    QLineEdit* editR;
    QLabel* labelIkedaParams;
    
    // Custom equations
    QLineEdit* editCustomP1;
    QLineEdit* editCustomP2;
    QLineEdit* editCustomP3;
    QLineEdit* editCustomP4;
    QLineEdit* editCustomX;
    QLineEdit* editCustomY;
    
    // Projective transformation: 3x3 matrix
    QLineEdit* editProjMatrix[3][3];
    QLabel* labelProjectiveSection;
    QWidget* widgetProjMatrixRows[3];
    
    // Measure computation
    QPushButton* buttonComputeMeasure;
    QPushButton* buttonComputeSpectrum;
    QPushButton* buttonToggleDisplay;
    QPushButton* buttonToggle3D;
    QPushButton* buttonToggleBundle;
    QPushButton* buttonToggleProjectiveBundle;
    QPushButton* buttonCheckInv;
    QLineEdit* editEpsilon;
    QLineEdit* editMaxIter;
    QLineEdit* editObservable;
};